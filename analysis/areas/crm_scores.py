# CRIME_* below are the OLD safety scores (replaced Dec 22 2026 by state/crime/scores.json); only SCHOOL is still used by scripts/area_insights.py.
# Copied from the CRM (Base44 NeighborhoodCrimeRanking / SchoolDistrictRanking), Dec 3 2026.
# Crime: the user's safety score (100 - 0.8 person - 0.3 property - 0.2 society, per 1,000 people); Pittsburgh
# neighborhoods from the 2024-25 police blotter, municipalities from PA UCR 2024 (est = Niche-grade fallback).
CRIME_MUNI = {"Mount Oliver": 46.69, "Glassport": 71.33, "White Oak": 80, "North Versailles": 84.67, "Wilkins Township": 83,
 "Churchill": 83, "Forest Hills": 87.06, "Millvale": 87, "McKees Rocks": 46.18, "Ingram": 83, "Crafton": 83, "Green Tree": 83,
 "Pleasant Hills": 90, "Baldwin Township": 97.31, "Brentwood": 82.51, "Duquesne": 59.75, "Munhall": 80, "Braddock": 77,
 "Wilkinsburg": 70.92, "Swissvale": 70, "Homestead": 15.75, "West Mifflin": 66.14, "Monroeville": 77.0, "Penn Hills": 78.89,
 "Avalon": 83.0, "Bethel Park": 83.0, "Bellevue": 88.36, "Whitaker": 90.0, "Mount Lebanon": 93.02, "Whitehall": 93.22}
CRIME_EST = {"White Oak", "Wilkins Township", "Churchill", "Millvale", "Ingram", "Crafton", "Green Tree", "Pleasant Hills",
 "Munhall", "Braddock", "Swissvale", "Monroeville", "Avalon", "Bethel Park", "Whitaker"}
CRIME_PGH = {"Fineview": 5.96, "South Side Flats": -98.71, "Elliott": 8.25, "Terrace Village": -3.32, "Regent Square": 70.44,
 "Upper Lawrenceville": 54.43, "Perry South": -3.13, "Swisshelm Park": 82.6, "Strip District": -37.72, "Squirrel Hill South": 68.35,
 "Spring Garden": 18.07, "Windgap": 52.9, "West Oakland": 44.04, "Summer Hill": 70.24, "Shadyside": 49.21, "Chateau": -10578.95,
 "St. Clair": 21.86, "Beechview": 50.49, "Stanton Heights": 77.34, "Sheraden": -0.72, "Spring Hill-City View": -13.03,
 "California-Kirkbride": -162.62, "Mt. Oliver": -28.44, "South Shore": -1872.41, "Troy Hill": 21.78, "Ridgemont": 77.18,
 "Upper Hill": 32.97, "South Oakland": 35.18, "Crawford-Roberts": -80.9, "Hazelwood": -23.76, "Point Breeze": 68.44,
 "Esplen": -20.19, "West End": -184.39, "Central Lawrenceville": 48.79, "East Hills": -31.12, "Mount Washington": 37.13,
 "Banksville": 66.83, "Bloomfield": 36.69, "Carrick": 2.82, "Chartiers City": 52.24, "Arlington": -12.89,
 "South Side Slopes": 29.49, "Brighton Heights": 51.4, "Central Oakland": 45.24, "Allegheny Center": -22.2,
 "East Allegheny": -214.56, "Central Business District": -371.94, "Homewood West": -88.79, "Friendship": 54.41,
 "Overbrook": 54.58, "Polish Hill": 46.96, "Central Northside": -1.35, "New Homestead": 75.9, "Highland Park": 65.53,
 "Marshall-Shadeland": -13.22, "Manchester": 17.48, "Crafton Heights": 32.73, "Allegheny West": 9.81, "Bon Air": 23.85,
 "Allentown": -97.09, "North Shore": -1258.8, "East Carnegie": 33.4, "Greenfield": 66.55, "Beltzhoover": -7.17,
 "Hays": -41.43, "Brookline": 58.63, "Fairywood": 54.67, "Bluff": 32.0, "Lincoln-Lemington-Belmar": -30.996,
 "Larimer": -85.89, "Lower Lawrenceville": 54.18, "Homewood North": -67.06, "Northview Heights": -34.43, "Perry North": 50.59,
 "Lincoln Place": 67.04, "Morningside": 74.26, "Westwood": 72.48, "East Liberty": -30.16, "Glen Hazel": -11.38,
 "Duquesne Heights": 69.67, "North Oakland": 71.85, "Oakwood": 57.27, "Middle Hill": -107.57, "Homewood South": -109.87,
 "Knoxville": -75.35, "Bedford Dwellings": -107.07, "Garfield": 27.75, "Squirrel Hill North": 84.88, "Point Breeze North": 1.31}
# SchoolDigger 0-1 (primary) and Niche grade
SCHOOL = {"Woodland Hills": (0.181, "B-"), "Wilkinsburg Borough": (0.293, "C"), "West Mifflin Area": (0.281, "C+"),
 "West Jefferson Hill": (0.918, "A"), "West Allegheny": (0.937, "A"), "Upper St. Clair": (0.989, "A+"), "Sto-Rox": (0.194, "C-"),
 "Steel Valley": (0.312, "C+"), "South Park": (0.671, "B+"), "South Fayette Township": (0.973, "A+"), "South Allegheny": (0.247, "D+"),
 "Shaler Area": (0.693, "B+"), "Riverview": (0.759, "A-"), "Quaker Valley": (0.93, "A"), "Plum Borough": (0.692, "A-"),
 "Pine-Richland": (0.972, None), "Penn Hills": (0.176, "C"), "Northgate": (0.431, "B"), "North Hills": (0.812, "A"),
 "North Allegheny": (0.97, "A+"), "Mt. Lebanon": (0.956, "A+"), "Moon Area": (0.877, "A"), "Montour": (0.904, "A+"),
 "McKeesport Area": (0.129, "C"), "Keystone Oaks": (0.827, "B+"), "Highlands": (0.427, "C-"), "Hampton Township": (0.976, "A+"),
 "Gateway": (0.652, "B+"), "Fox Chapel Area": (0.977, "A+"), "Elizabeth Forward": (0.746, "B+"), "East Allegheny": (0.247, "D+"),
 "Deer Lakes": (0.622, "B"), "Cornell": (0.261, "C+"), "Clairton City": (0.117, "C-"), "Pittsburgh Public Schools": (0.316, "B-"),
 "Chartiers Valley": (0.641, "B+"), "Carlynton": (0.487, "B-"), "Brentwood Borough": (0.44, "B"), "Bethel Park": (0.88, "A-"),
 "Baldwin-Whitehall": (0.551, "B"), "Avonworth": (0.843, "B+"), "Allegheny Valley": (0.485, "C"), "Duquesne City": (None, None)}
