"""Which room a listing photo shows, and which photos of a house to keep (scripts/photo_copies.py).

Room: a free image model (OpenCLIP ViT-B-16-plus-240, runs on the workflow's own CPU) compares each photo with short
descriptions of each room. Checked Dec 25 2026 against 300 hand-labeled photos: bathrooms 78/78, kitchens 91/95,
basements 28/32, outside 32/32; bedrooms and living rooms get mixed up with halls and other empty rooms.

Pick (user, Dec 25 2026): 1 front, 1 back, 2 kitchen, 1 living room, 4 bathroom, 1 basement, 2 bedroom = 12. A place the
listing can't fill goes to a 3rd kitchen photo, then another living room, basement, bedroom and so on. Within a room the
clearest and least alike photos win, so bathroom photos spread over different bathrooms and angles.
"""
import torch

ROOMS = {
    "front": ["a photo of the front of a house from the street", "the front exterior of a home with a front door and porch",
              "curb view of a brick house facade", "a row house front seen from the street"],
    "back": ["the back of a house seen from the backyard", "rear exterior of a house with a deck or patio", "the back side of a home with a yard"],
    "yard": ["a backyard lawn without a house", "an aerial drone photo of a neighborhood", "a yard with trees and grass", "a view of the street",
             "a wooden deck or patio", "a side yard", "a skyline or water view"],
    "kitchen": ["a kitchen with cabinets and appliances", "a kitchen with a stove and refrigerator", "a kitchen sink and counter"],
    "living": ["a living room", "an empty living room with a large window", "a living room with a fireplace", "a family room with a sofa"],
    "dining": ["a dining room with a table", "a dining area with a chandelier"],
    "bathroom": ["a bathroom with a toilet and sink", "a bathroom with a bathtub and shower", "a bathroom vanity and mirror", "a tiled shower"],
    "bedroom": ["a bedroom with a bed", "an empty bedroom with a closet", "a small carpeted bedroom"],
    "basement": ["an unfinished basement with concrete floor", "a finished basement", "a basement with a furnace and water heater",
                 "a basement with block walls"],
    "laundry": ["a laundry room with a washer and dryer"],
    "garage": ["the inside of a garage", "a detached garage in a yard", "a garage door"],
    "other": ["a hallway", "a staircase", "an attic", "an empty walk-in closet", "an entryway with a front door seen from inside",
              "a sunroom or enclosed porch"],
    "junk": ["a floor plan drawing", "a black and white floor plan with room sizes", "a map", "a page of text or a document", "a company logo or sign"],
}
NAMES = list(ROOMS)
IX = {k: i for i, k in enumerate(NAMES)}
WANT = [("front", 1), ("back", 1), ("kitchen", 2), ("living", 1), ("bathroom", 4), ("basement", 1), ("bedroom", 2)]
FILL = ["kitchen", "living", "basement", "bedroom", "bathroom", "dining", "back", "laundry", "yard", "garage", "other"]
ORDER = {k: i for i, k in enumerate([k for k, _ in WANT] + ["dining", "laundry", "yard", "garage", "other"])}
SAME = 0.97        # photos more alike than this count as the same shot


class Rooms:
    def __init__(self, pretrained="laion400m_e32"):
        import open_clip
        name = "ViT-B-16-plus-240"
        self.m, _, self.pp = open_clip.create_model_and_transforms(name, pretrained=pretrained)
        self.m.eval()
        tok = open_clip.get_tokenizer(name)
        feats, own = [], []
        with torch.no_grad():
            for i, k in enumerate(NAMES):
                f = self.m.encode_text(tok(ROOMS[k]))
                feats.append(f / f.norm(dim=-1, keepdim=True))
                own += [i] * len(f)
        self.T, self.own = torch.cat(feats), torch.tensor(own)

    def __call__(self, images):
        """PIL images -> (chance per room, image features)."""
        P, F = [], []
        with torch.inference_mode():
            for k in range(0, len(images), 32):
                f = self.m.encode_image(torch.stack([self.pp(i) for i in images[k:k + 32]]))
                f = f / f.norm(dim=-1, keepdim=True)
                p = torch.zeros(len(f), len(NAMES))
                p.index_add_(1, self.own, (100 * f @ self.T.T).softmax(-1))
                P.append(p)
                F.append(f)
        return torch.cat(P), torch.cat(F)


def pick(P, F, n=12):
    """-> [(photo index, room)] in display order, and the wanted rooms that came up short."""
    top = [int(x) for x in P.argmax(1)]
    # a listing nearly always opens with the front of the house
    if float(P[0][IX["front"]] + P[0][IX["back"]]) > float(P[0].sum()) * 0.5:
        top[0] = IX["front"]
        P = P.clone()
        P[0][IX["front"]] += 1
    sim = F @ F.T
    tag, short = {}, []

    def add(room, count):
        got = 0
        while got < count and len(tag) < n:
            limit = 0.90 if room == "back" else SAME   # a second view of the front is not the back
            c = [i for i in range(len(top)) if i not in tag and top[i] == IX[room]
                 and all(float(sim[i][j]) < (limit if tag[j] == "front" else SAME) for j in tag)]
            if not c:
                break
            same = [j for j in tag if tag[j] == room]
            best = max(c, key=lambda i: float(P[i][IX[room]]) - (1.5 * max(float(sim[i][j]) for j in same) if same else 0))
            tag[best] = room
            got += 1
        return got

    for room, count in WANT:
        if add(room, count) < count:
            short.append(room)
    while len(tag) < n:                                 # one more of each room in turn, in FILL order
        if not sum(add(room, 1) for room in FILL):
            break
    return sorted(tag.items(), key=lambda x: (ORDER[x[1]], x[0])), short
