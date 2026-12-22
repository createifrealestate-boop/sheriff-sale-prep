var reportByValueCtrl = "AgencyByReportBy", offenseCtrl = "ReportOffenses",
    drilldownCtrl = "DrillDownReportIDs",
    agencyHavingSRSDataCtrl = "AgencyHavingSRSData", reportByValueCountyCtrl = "AgencyByReportByCounty",
    adminAgencyCtrl = "AdminAgency", adminAgencyByReportByCtrl = "AMTAgencyByReportBy"//Adding field for MultiSelect DropDown 

var fromDate, toDate, reportType, reportIDs, drillDownIDs, reportURL;
var DrilldownValues;
$("#" + reportByValueCtrl + ",#" + drilldownCtrl + ",#" + agencyHavingSRSDataCtrl + ",#" + adminAgencyCtrl + ",#" + adminAgencyByReportByCtrl).change(function (evt, selObj) {
    ReportHelper.ProcessNegativeOne(this.id, selObj);
});

$("#" + offenseCtrl).change(function (evt, selObj) {
    ReportHelper.ForTopFiveOffenses(this.id, selObj, 'T5');
    ReportHelper.ProcessNegativeOne(this.id, selObj);
});


//Return Call Back Function
function ReturnCallback() {
    window.location.href = applicationBaseURL + "ReportsIndex/List";
}

var ReportHelper = {
    MonthYearInitializer: function (MonthYearCtrl) {
        if (MonthYearCtrl != "") {
            var currDate = new Date();
            var lastDay = new Date(currDate.getFullYear(), currDate.getMonth() + 1, 0);
            var remDays = lastDay.getDay() - currDate.getDay();
            var endRange = getEndRange("MY");
            //NIBRS - 7036 - Angular JS Rewrite - For Missing Submissions Report and Higy/LowSubmission Report, current and after months should be disabled
            $(MonthYearCtrl).each(function (idx, ctrl) {
                if ((ctrl.id == "AdminEndMonthYear" && pageViewID == 6009) || (pageViewID == 965 && (ctrl.id == "FromMonthYear" || ctrl.id == "ToMonthYear")) ) {
                    endRange = '-1m';
                }
            });

            $(MonthYearCtrl).bootstrapDP({
                format: "M - yyyy",
                viewMode: "years",
                minViewMode: "months",
                autoclose: true,
                orientation: "left",
                endDate: endRange
            })
            $(MonthYearCtrl).each(function (idx, ctrl) {
                var cd = $("#" + ctrl.id).bootstrapDP('getDate');
                if (cd != null) {
                    var sd = new Date(cd.getFullYear(), cd.getMonth(), 1);
                    $("#" + ctrl.id).bootstrapDP('setDate', sd);
                }
            });
            $(MonthYearCtrl).on('keyup', function (e) {
                $(MonthYearCtrl).bootstrapDP('hide');
            });
        }
    },
    InitializeDatePicker: function (dateCtrl) {
        if (dateCtrl != undefined) {
            $(dateCtrl).bootstrapDP({
                format: "mm/dd/yyyy",
                viewMode: "days",
                minViewMode: "days",
                autoclose: true,
                orientation: "left",
                endDate: '+0d'
            });
            $(dateCtrl).on('keyup', function (e) {
                $(dateCtrl).bootstrapDP('hide');
            });
        }
    },
    CategoryByOnChangeCall: function (DistributionByCtrl, DistributionCategoryByCtrl, ArrestDistributionAgeCategoryCtrl) {
        this.CategoryChange(DistributionByCtrl, DistributionCategoryByCtrl, ArrestDistributionAgeCategoryCtrl);
        //this.ByChange(DistributionByCtrl, DistributionCategoryByCtrl, ArrestDistributionAgeCategoryCtrl);
    },
    CategoryChange: function (DistributionByCtrl, DistributionCategoryByCtrl, ArrestDistributionAgeCategoryCtrl) {

        var selectedCategory = $(DistributionByCtrl).val();
        var selectedBy = $(DistributionCategoryByCtrl).val();
        $(DistributionCategoryByCtrl).empty();
        $.each(dcOptions, function (key, value) {

            if ((selectedCategory.toString().toLowerCase().indexOf("offender") >= 0) && (value.id.toString().toLowerCase().indexOf("offender") >= 0)) {
                $(DistributionCategoryByCtrl).append($('<option>', { value: value.id, text: value.name }));
            }
            else if ((selectedCategory.toString().toLowerCase().indexOf("victim") >= 0) && (value.id.toString().toLowerCase().indexOf("victim") >= 0)) {
                $(DistributionCategoryByCtrl).append($('<option>', { value: value.id, text: value.name }));
            }
            else if ((selectedCategory.toString().toLowerCase().indexOf("offender") < 0) && (value.id.toString().toLowerCase().indexOf("offender") < 0)) {
                $(DistributionCategoryByCtrl).append($('<option>', { value: value.id, text: value.name }));
            }
            //if (((selectedCategory.toString().toLowerCase().indexOf("offender") >= 0) && (value.id.toString().toLowerCase().indexOf("victim") < 0)) ||
            //        ((selectedCategory.toString().toLowerCase().indexOf("victim") >= 0) && (value.id.toString().toLowerCase().indexOf("offender") < 0))) {
            //    //$(DistributionCategoryByCtrl).push({ key: key, value: value });
            //    $(DistributionCategoryByCtrl).append($('<option>', { value: value.id, text: value.name }));

            //    console.log('if : ' + value.name);
            //}
            //else if ((selectedCategory.toString().toLowerCase().indexOf("victim") < 0) && (selectedCategory.toString().toLowerCase().indexOf("offender") < 0)) {
            //    $(DistributionCategoryByCtrl).append($('<option>', { v41alue: value.id, text: value.name }));
            //    console.log('else if : ' + value.name);
            //}

        });
        if (selectedBy == undefined || selectedBy == null || selectedBy == "") {
            selectedBy = $(DistributionCategoryByCtrl + " option:eq(0)").val();
        }
        else if ((selectedCategory.toString().toLowerCase().indexOf("offender") > -1 && selectedBy.toString().toLowerCase().indexOf("offender") == -1)
            || (selectedCategory.toString().toLowerCase().indexOf("offender") == -1 && selectedBy.toString().toLowerCase().indexOf("offender") > -1)) {
            selectedBy = $(DistributionCategoryByCtrl + " option:eq(1)").val();
        }

        $(DistributionByCtrl).val(selectedCategory);
        $(DistributionCategoryByCtrl).val(selectedBy);
        $(DistributionCategoryByCtrl).trigger("change");
    },
    ByChange: function (DistributionByCtrl, DistributionCategoryByCtrl, ArrestDistributionAgeCategoryCtrl) {

        var selectedBy = $(DistributionCategoryByCtrl).val();
        var selectedCategory = $(DistributionByCtrl).val();
        //$(DistributionByCtrl).empty();

        //$.each(dcOptions, function (key, value) {

        //    if (((selectedBy.toString().toLowerCase().indexOf("offender") >= 0) && (value.id.toString().toLowerCase().indexOf("victim") < 0)) ||
        //        ((selectedBy.toString().toLowerCase().indexOf("victim") >= 0) && (value.id.toString().toLowerCase().indexOf("offender") < 0))) {
        //        $(DistributionByCtrl).append($('<option>', { value: value.id, text: value.name }));
        //    }
        //    else if ((selectedBy.toString().toLowerCase().indexOf("victim") < 0) && (selectedBy.toString().toLowerCase().indexOf("offender") < 0)) {
        //        $(DistributionByCtrl).append($('<option>', { value: value.id, text: value.name }));
        //    }

        //});

        if (selectedBy.toString().toLowerCase().indexOf("age") > 0 || selectedCategory.toString().toLowerCase().indexOf("age") > 0) {
            $(ArrestDistributionAgeCategoryCtrl + 'G').slideDown();
        }
        else {
            $(ArrestDistributionAgeCategoryCtrl + 'G').slideUp();
        }
        //$(DistributionByCtrl).val(selectedCategory);
        //$(DistributionCategoryByCtrl).val(selectedBy);
    },
    arrestCategoryByOnChangeCall: function (DistributionByCtrl, DistributionCategoryByCtrl, ArrestDistributionAgeCategoryCtrl) {
        if ($(DistributionByCtrl).val().toLowerCase().indexOf("age") >= 0 || $(DistributionCategoryByCtrl).val().toLowerCase().indexOf("age") >= 0) {
            $(ArrestDistributionAgeCategoryCtrl + 'G').slideDown();
        }
        else {
            $(ArrestDistributionAgeCategoryCtrl + 'G').slideUp();
        }
    },
    ReloadPostbackData: function (ReportByCtrl, AgencyReportByCtrl, DrillDownCtrl, MonthYearCtrls, PostbackJsonData) {

        if (typeof showDrilldownCtrlBydefault === "undefined") {
            showDrilldownCtrlBydefault = false;
        }
        if (typeof isPASRS === "undefined") {
            isPASRS = false;
        }

        // Hide Drilldown Dropdown Control as Default
        if ($(DrillDownCtrl) != undefined && showDrilldownCtrlBydefault) {
            $(DrillDownCtrl + 'G').show();
        } else {
            $(DrillDownCtrl + 'G').hide();
        }

        ReportHelper.MonthYearInitializer(MonthYearCtrls);

        var reportBy = $(ReportByCtrl).val();

        $('#dataForm').submit(function () {
            //NIBRS 6863: Report Center multiple click issue
            //CA-AMT Summary report uses this .js file but doesn't have the field "reportByValueCtrl", so it returns 'undefined'.
            if (typeof $("#" + reportByValueCtrl).val() === "undefined") {
                return true;
            }
            else if ($("#" + reportByValueCtrl).val() == null && $("#" + reportByValueCountyCtrl).val() != null) {
                return true;
            }
            else if ($("#ValidationDisplay").is(":visible") || $("#" + reportByValueCtrl).val() == null) {
                return false;
            } 
        });
        // Set Change events
        $(ReportByCtrl).change(function () {
            reportBy = $(ReportByCtrl).val();                      
            $(AgencyReportByCtrl).empty(); 

            if ($("#reportID").val() == 45) {                                                   
                LoadAgencyCountyDropDownData.ShowHide(reportBy);               
                LoadAgencyCountyDropDownData.CheckIfExists(reportBy);                
            }
             else {                         
                LoadDropDownData.CheckIfExists(reportBy);
            }            
        });

        $(AgencyReportByCtrl).change(function () {
            if ($(DrillDownCtrl) != undefined) {
                if (showDrilldownCtrlBydefault != undefined) {
                    setTimeout(function () {
                        $(DrillDownCtrl).empty();
                        //var ReportBy = $("#NIBRSReportBy").val();
                        var AgencyByReportBy = $(AgencyReportByCtrl).val();

                        const avoidTheseReportIDs = ["83", "87"];
                        const reportID = $("#reportID").val();

                        if ((reportBy == 'Agency' || reportBy == 'Municipality') && (AgencyByReportBy != null && ((AgencyByReportBy != -1 && !isPASRS) || showDrilldownCtrlBydefault))) {
                            //NIBRS - 7036 - Angular JS Rewrite - Anomaly Report - dropdown is not multiselect. join function not required                            
                            if (!avoidTheseReportIDs.includes(reportID)) {
                                ReportHelper.LoadDrilldownValues(ReportByCtrl, DrillDownCtrl, reportBy, AgencyByReportBy.join());
                            }
                        }
                        else {
                            $(DrillDownCtrl + 'G').slideUp();
                        }
                    }, 10)
                }
            }
        });

        var selectedValues;
        var agencyByReportBy;

        if ($("#reportID").val() == 45) {

            if (reportBy == "County") {
                selectedValues = $(AgencyByReportByCounty).attr("value");
            }
            else {
                selectedValues = $(AgencyReportByCtrl).attr("value");
            }

            agencyByReportBy = (selectedValues != null) ? selectedValues.split(",") : [''];

            if (reportBy != null && reportBy != undefined) {
                LoadAgencyCountyDropDownData.CheckIfExists(reportBy, agencyByReportBy);
            }
        }
        else {
            selectedValues = $(AgencyReportByCtrl).attr("value");
            agencyByReportBy = (selectedValues != null) ? selectedValues.split(",") : [''];

           if (reportBy != null && reportBy != undefined) {
                   LoadDropDownData.CheckIfExists(reportBy, agencyByReportBy);
             }
        }

        for (var i = 0; i < PostbackJsonData.length; i++) {
            try {
                var dc = PostbackJsonData[i];
                if ($.trim($("#" + dc.ControlCode).val()) == "") {
                    var selectedValues = $("#" + dc.ControlCode).attr("value");
                    if ($.trim(selectedValues) != "") {
                        var selectOptions;
                        if (selectedValues.indexOf(',') > -1) {
                            selectOptions = selectedValues.split(",");
                        } else {
                            selectOptions = selectedValues;
                        }

                        if (dc.ControlCode == 'DrillDownReportIDs')
                            DrilldownValues = selectOptions;

                        $("#" + dc.ControlCode).val(selectOptions);
                    }
                }
            } catch (e) { }
        }
    }, 
    //Load values to dopdown (Common)
    LoadValuestoDropdown: function (id, data) {
        $('#' + id).empty();
        $.each(data, function (key, value) {
            var optn = document.createElement('OPTION');
            optn.text = value.Description;
            optn.value = value.Value;
            $('#' + id).append(optn);
        });

        if ($.trim($('#' + id).val()) == "") {
            var selectedValues = $('#' + id).attr('value');
            if ($.trim(selectedValues) != "") {
                var selectOptions;
                if (selectedValues.indexOf(',') > -1) {
                    selectOptions = selectedValues.split(",");
                } else {
                    selectOptions = selectedValues;
                }
                $('#' + id).val(selectOptions);
            }
        }
    },
    SetDistributionAgeCategoryVisibility: function (DistributionCtrl, AgeCategoryCtrl) {
        var distributionVal = $(DistributionCtrl).val();
        if (distributionVal.toLowerCase().indexOf("age") >= 0) {
            $(AgeCategoryCtrl).slideDown();
        }
        else {
            $(AgeCategoryCtrl).slideUp();
        }
    },
    LoadDrilldownValues: function (ReportByCtrl, DrillDownReportIDsCtrl, typ, val) {
        //Proceed only if report by values present & agencybyreporby should not have the value as "ALL" 
        //or "the state can have the access to show the drilldown control by default."
        if (typ != undefined && ((val != '-1' && !isPASRS) || showDrilldownCtrlBydefault) ) {
            $(DrillDownReportIDsCtrl).empty();
            $.ajax({
                type: "GET",
                url: applicationURL + "GetReportByDrillDownValues",
                datatype: "JSON",
                data: { ReportType: typ, ReportIDs: val },
                contentType: "application/json; charset=utf-8",
                success: function (data) {
                    if (data != null && data != undefined && data.length > 1) {
                        var ReportBy = $(ReportByCtrl).val();
                        ReportHelper.LoadValuestoDropdown('DrillDownReportIDs', data);
                        $(DrillDownReportIDsCtrl + 'Label').css('font-weight', 'bold');
                        if (ReportBy == 'Agency') {
                            $(DrillDownReportIDsCtrl + 'Label').text('Municipality:');
                        }
                        else {
                            $(DrillDownReportIDsCtrl + 'Label').text('Agency:');
                        }
                        $(DrillDownReportIDsCtrl).val('-1');
                        $(DrillDownReportIDsCtrl + 'G').slideDown();
                    }
                    else {
                        $(DrillDownReportIDsCtrl + 'G').slideUp();
                    }
                    if (DrilldownValues)
                        $(DrillDownReportIDsCtrl).val(DrilldownValues);

                    DrilldownValues = undefined;
                    $(DrillDownReportIDsCtrl).trigger('chosen:updated')
                },
                error: function (jqXHR, textStatus, errorThrown) {
                    alert("Error updating dropdowns: " + errorThrown);
                }
            });
        }
    },
    CheckControlExists: function (ctrlCode) {
        return $("#" + ctrlCode).length > 0;
    },
    ProcessNegativeOne: function (id, selObj) {
        if (ReportHelper.CheckControlExists(id) && $("#" + id).hasClass("chzn-select") && $("#" + id).attr("multiple")) {
            var ddlVal = $("#" + id).val();
            var select = document.getElementById(id);
            if (select.options[0].value == '-1') {
                if (ddlVal != null && ddlVal != undefined && ddlVal.length > 1 && jQuery.inArray("-1", select) == '-1') {
                    for (i = 0; i < select.length; i++) {
                        if (select.options[i].value == '-1') {
                            select.remove(i);
                            $("#" + id).trigger('chosen:updated')
                        }
                    }
                }
                //If no -1, add
                if ($("#" + id).find("option[value=-1]").length == 0) {
                    $("#" + id).prepend("<option value='-1'>All</option");
                }
                //if -1 selected, deselect all
                if (selObj && selObj.selected == "-1") {
                    $("#" + id).val(["-1"]);
                } else if (ddlVal == null || (Array.isArray(ddlVal) && ddlVal.length == 0)) {//if nothing added, select all by default
                    $("#" + id).val(["-1"]);
                }
                $("#" + id).trigger("chosen:updated");

            }
            else {
                if (selObj == '-1') {
                    $("#" + id).val('-1');
                }
                else {
                    $("#" + id).val(select.options[0].value);
                }
                $("#" + id).trigger('chosen:updated');
            }
        }
    },
    ForTopFiveOffenses: function (id, selObj, CheckVal) {
        if (ReportHelper.CheckControlExists(id) && $("#" + id).hasClass("chzn-select") && $("#" + id).attr("multiple")) {
            var returnVal = '-1';
            var Val = $("#" + id).val();
            if (Val) {
                if ($('#' + id).find("option[value='" + CheckVal + "']").length) {
                    var IfExists = Val.filter(function (x) { return x == CheckVal }).length > 0;
                    if (selObj && selObj.selected == CheckVal) {
                        returnVal = selObj.selected;
                    }
                    else {
                        if (Val.length > 1)
                            returnVal = IfExists ? Val.filter(function (x) { return x != 'T5' }) : Val;
                        else
                            returnVal = Val;
                    }
                }
                else {
                    returnVal = Val;
                }
            }
            $('#' + id).val(returnVal);
            $("#" + id).trigger('chosen:updated')
        }
    }
}

var LoadDropDownData = {
    ReportByCtrl: '',
    AgencyReportByCtrl: '',
    ReportByDataUrl: '',
    DropdownValues: [],
    CallAndFill: function (type, defaultValues) {

        var codeValueDescription;
        var reportTypeValue;

        //NIBRS - 7036 - Angular JS Rewrite -Anomaly Reports - using this function with different data paths for filling Agency / County
        if ((pageViewID === 1902 || pageViewID === 6010) && type === "Agency") {
            codeValueDescription = LoadDropDownData.AgencyCodeValueDescription;
        } else if ((pageViewID === 1902 || pageViewID === 6010) && type === "County") {
            codeValueDescription = LoadDropDownData.CountyCodeValueDescription;
        } else {
            reportTypeValue = type;
        }

        var requestData = {};

        if (pageViewID === 1902 || pageViewID === 6010) {
            requestData.codeValueDescription = codeValueDescription;
        } else {
            requestData.ReportType = reportTypeValue;
        }


        $.ajax({
            type: "GET",
            url: applicationURL + LoadDropDownData.ReportByDataUrl, //"GetNIBRSReportByDropDownValues",
            datatype: "JSON",
          //  data: { ReportType: type },
            data: requestData,
            contentType: "application/json; charset=utf-8",
            success: function (data) {
                LoadDropDownData.AssignData(type, data, defaultValues);
            },
            error: function (jqXHR, textStatus, errorThrown) {
                LoadDropDownData.AssignData("-1", null, defaultValues);
            }
        });
    },
    SetValues: function (data, selectedValues) {
        $(LoadDropDownData.AgencyReportByCtrl).empty();
        if (data != null)
            $.each(data, function (key, value) {
                var optn = document.createElement("OPTION");
                optn.text = value.Description;
                optn.value = value.Value;
                $(LoadDropDownData.AgencyReportByCtrl).append(optn);
            });
        if (data && selectedValues) {
            $(LoadDropDownData.AgencyReportByCtrl).val(selectedValues);
        }     
        $(LoadDropDownData.AgencyReportByCtrl).trigger('chosen:updated').trigger('liszt:updated');
        $(LoadDropDownData.AgencyReportByCtrl).trigger("change");
    },
    CheckIfExists: function (type, defaultValues) {
        LoadDropDownData.SetLabelText(type);
        //NIBRS - 7036 - Angular JS Rewrite - Anomaly Reports - Set logged in Agency as default agency in dropdown
        if ($("#reportID").val() == 83 && type == "Agency" && (defaultValues == undefined || defaultValues == "" || defaultValues == "-1")) {
            defaultValues = loggedinAgencyId;
        }   
        if (LoadDropDownData.DropdownValues[type] != undefined) {
            LoadDropDownData.SetValues(LoadDropDownData.DropdownValues[type], defaultValues);
        }
        else {
            if (type == "Agency" && pageViewID == 752) {
                //MACR Review Report
                type = "AgenciesByTag|ZSSD";
            }
            LoadDropDownData.CallAndFill(type, defaultValues);
        }

    },
    AssignData: function (type, data, defaultValues) {
        LoadDropDownData.DropdownValues[type] = data;
        LoadDropDownData.SetValues(data, defaultValues);
    },
    SetLabelText: function (type) {
        $(LoadDropDownData.AgencyReportByCtrl + 'Label').css('font-weight', 'bold');
        if (type == 'RepCode') {
            var hasStateCode = true;
            if (typeof stateCode === "undefined") {
                hasStateCode = false;
            }
            if (hasStateCode && stateCode == "TX") {
                $(LoadDropDownData.AgencyReportByCtrl + 'Label').text('Region Code:');
            }
            else {
                $(LoadDropDownData.AgencyReportByCtrl + 'Label').text('Rep Code:');
            }
        }
        else {
            $(LoadDropDownData.AgencyReportByCtrl + 'Label').text(type + ':');
        }
    }
}

//two different controls for Agency and County - agency is multi select, county is single select
var LoadAgencyCountyDropDownData = {
    ReportByCtrl: '',
    AgencyByDataUrl: '',
    CountyByDataUrl: '',
    AgencyReportByCtrl: '',
    CountyReportByCtrl: '',
    CodeValueDescription: '',
    DropdownValues: [],
    ShowHide: function (type) {        
        if (type == "Agency") {            
            $("#AgencyByReportByG").show();
            $("#AgencyByReportByCountyG").hide();
          }
        else {            
            $("#AgencyByReportByG").hide();
            $("#AgencyByReportByCountyG").show();
         }
    },
    CallAndFillAgency: function (type, defaultValues) {
        $.ajax({
            type: "GET",
            url: applicationURL + LoadAgencyCountyDropDownData.AgencyByDataUrl, //"GetNIBRSReportByDropDownValues",
            datatype: "JSON",
            data: { ReportType: type },
            contentType: "application/json; charset=utf-8",
            success: function (data) {
                LoadAgencyCountyDropDownData.AssignData(type, data, defaultValues);
            },
            error: function (jqXHR, textStatus, errorThrown) {
                LoadAgencyCountyDropDownData.AssignData("-1", null, defaultValues);
            }
        });
    },
    CallAndFillCounty: function (type, defaultValues) {
        $.ajax({
            type: "GET",
            url: applicationURL + LoadAgencyCountyDropDownData.CountyByDataUrl,
            datatype: "JSON",
            data: { codeValueDescription: LoadAgencyCountyDropDownData.CodeValueDescription },
            contentType: "application/json; charset=utf-8",
            success: function (data) {
                LoadAgencyCountyDropDownData.AssignData(type, data, defaultValues);
            },
            error: function (jqXHR, textStatus, errorThrown) {
                LoadAgencyCountyDropDownData.AssignData("-1", null, defaultValues);
            }
        });
    },
    SetValuesCounty: function (data, selectedValues) {
        $(LoadAgencyCountyDropDownData.CountyReportByCtrl).empty();
        if (data != null)
            $.each(data, function (key, value) {
                var optn = document.createElement("OPTION");
                optn.text = value.Description;
                optn.value = value.Value;
                $(LoadAgencyCountyDropDownData.CountyReportByCtrl).append(optn);
            });
        if (data && selectedValues) {
            $(LoadAgencyCountyDropDownData.CountyReportByCtrl).val(selectedValues);
        }
        $(LoadAgencyCountyDropDownData.CountyReportByCtrl).trigger("change");
    },
    SetValuesAgency: function (data, selectedValues) {
        $(LoadAgencyCountyDropDownData.AgencyReportByCtrl).empty();
        if (data != null)
            $.each(data, function (key, value) {
                var optn = document.createElement("OPTION");
                optn.text = value.Description;
                optn.value = value.Value;
                $(LoadAgencyCountyDropDownData.AgencyReportByCtrl).append(optn);
            });
        if (data && selectedValues) {
            $(LoadAgencyCountyDropDownData.AgencyReportByCtrl).val(selectedValues);
        }
        $(LoadAgencyCountyDropDownData.AgencyReportByCtrl).trigger("change");
    },
    CheckIfExists: function (type, defaultValues) {
        LoadAgencyCountyDropDownData.SetLabelText(type);

        if (type == "Agency") {
            if (LoadAgencyCountyDropDownData.DropdownValues[type] != undefined) {
                LoadAgencyCountyDropDownData.SetValuesAgency(LoadAgencyCountyDropDownData.DropdownValues[type], defaultValues);
            }
            else {
                LoadAgencyCountyDropDownData.CallAndFillAgency(type, defaultValues);
            }
        }
        else {

            if (LoadAgencyCountyDropDownData.DropdownValues[type] != undefined) {
                LoadAgencyCountyDropDownData.SetValuesCounty(LoadAgencyCountyDropDownData.DropdownValues[type], defaultValues);
            }
            else {
                LoadAgencyCountyDropDownData.CallAndFillCounty(type, defaultValues);
            }
        }
    },
    AssignData: function (type, data, defaultValues) {
        LoadAgencyCountyDropDownData.DropdownValues[type] = data;

        if (type == "Agency") {
            LoadAgencyCountyDropDownData.SetValuesAgency(data, defaultValues);
        }
        else {
            LoadAgencyCountyDropDownData.SetValuesCounty(data, defaultValues);
        }
    },
    SetLabelText: function (type) {

       if (type == "Agency") {
            $(LoadAgencyCountyDropDownData.AgencyReportByCtrl + 'Label').css('font-weight', 'bold');            
            $(LoadAgencyCountyDropDownData.AgencyReportByCtrl + 'Label').text(type + ':');
        }
        else {
            $(LoadAgencyCountyDropDownData.CountyReportByCtrl + 'Label').css('font-weight', 'bold');            
            $(LoadAgencyCountyDropDownData.CountyReportByCtrl + 'Label').text(type + ':');
        }
    }
}

//NIBRS 6877 - Changes to TX Family Violence and Sexual Assault Report
$("#TexasReportType").on('change', function () {

    if ($("#TexasReportType").val() == "2") {
            //"IncidentStartDate" for SexualAssault, "StartDate" for FamilyViolence.
            var startDateElement = (pageViewID == 735) ? $("#IncidentStartDate") : $("#StartDate");
            var endDateElement = (pageViewID == 735) ? $("#IncidentEndDate") : $("#EndDate");

            var endDate = new Date(endDateElement.val());

            //Subtract 1 month from the end date
            endDate.setMonth(endDate.getMonth() - 1);
            $(startDateElement).val(formatDate(endDate));        
    }    
});

function formatDate(date) {
    var month = date.getMonth() + 1; // Adding 1 because getMonth() is index-based.
    var day = date.getDate();
    var year = date.getFullYear();

    return (month < 10 ? '0' : '') + month + '/' + (day < 10 ? '0' : '') + day + '/' + year;
}

var dcOptions = [
    { "id": "TimeOfDay", "name": "Time of Day" },
    { "id": "DayOfWeek", "name": "Day of Week" },
    { "id": "Victim-Sex", "name": "Victim Sex" },
    { "id": "Victim-Age", "name": "Victim Age" },
    { "id": "Victim-Race", "name": "Victim Race" },
    { "id": "Victim-Ethnicity", "name": "Victim Ethnicity" },
    { "id": "Victim-ResidentStatus", "name": "Victim Resident Status" },
    { "id": "Offender-Sex", "name": "Offender Sex" },
    { "id": "Offender-Age", "name": "Offender Age" },
    { "id": "Offender-Race", "name": "Offender Race" },
    { "id": "Offender-Ethnicity", "name": "Offender Ethnicity" },
    { "id": "LocationType", "name": "Location Type" },
    { "id": "OffenseAttemptedCompleted", "name": "Offense Attempted/Completed" },
    { "id": "Clearance", "name": "Clearance" }
];

var returnStatus_selector = "#SummaryGrid"
var pager_selector = "#SummaryGrid-pager";
var resizeGridBy = 20;
var colHeader, colModel, colData;
var agencyIDs = agencyid;
var reportYear = new Date().getFullYear();
var IsCurrent = false;
var Url = "";
jQuery(function ($) {
    if (pageViewID == 464) {
        $(window).on('resize.jqGrid', function () {
            $(returnStatus_selector).jqGrid('setGridWidth', ($(".page-content").width() - resizeGridBy));
        })
        //resize on sidebar collapse/expand
        var parent_column = $(returnStatus_selector).closest('[class*="col-"]');
        $(document).on('settings.ace.jqGrid', function (ev, event_name, collapsed) {
            if (event_name === 'sidebar_collapsed' || event_name === 'main_container_fixed') {
                //setTimeout is for webkit only to give time for DOM changes and then redraw!!!
                setTimeout(function () {
                    $(returnStatus_selector).jqGrid('setGridWidth', (parent_column.width() - resizeGridBy));
                }, 0);
            }
        });
        SummaryReturnStatus.LoadGrid();
    }
    else if (pageViewID == 970 || pageViewID == 887 || pageViewID == 969) {
        // Incidents By ORI JQ Grid report logic should come here. The changes are not yet synched to ID branch
    }
    else {
        //do nothing
    }
    

});
var SRSagencyIDs, SRSreportyear, returnStatusURL
var SummaryReturnStatus = {
    LoadGrid: function () {
        jQuery(function ($) {
            returnStatusURL = SummaryReturnStatus.GetURL();
            jQuery(returnStatus_selector).jqGrid({
                url: returnStatusURL,
                datatype: "json",
                height: 630,
                colNames: ['Agency Name', 'Month', 'Submission Type', 'Return A', 'Suppl Return A', 'Homicide', 'LEOKA', 'ASRE Arrest', 'ASRE Victim', 'Arson', 'Human Trafficking', 'Persons Charged', 'Zero Report',' Is College Campus'],
                colModel: [
                    { name: 'Agency Name', index: 'AgencyName', width: 40, editable: false, formoptions: { elmsuffix: ' *' }, formatter: {} },
                    { name: 'Month', index: 'Month', width: 15, editable: false, formoptions: { elmsuffix: ' *' }, formatter: {} },
                    //{ name: 'ReportYear', index: 'ReportYear', width: 15, editable: false, formoptions: { elmsuffix: ' *' }, formatter: {} },
                    { name: 'SubmissionTypeDesc', index: 'SubmissionTypeDesc', width: 15, editable: false, formoptions: { elmsuffix: ' *' }, formatter: {} },
                    { name: 'ReturnAStatus', index: 'ReturnAStatus', width: 20, editable: false, formoptions: { elmsuffix: ' *' }, cellattr: futureMonthattr, formatter: quickLinkformatter },
                    { name: 'SupplReturnAStatus', index: 'SupplReturnAStatus', width: 20, editable: false, formoptions: { elmsuffix: ' *' }, cellattr: futureMonthattr, formatter: CCDataformatter },
                    { name: 'HomicideStatus', index: 'HomicideStatus', width: 20, editable: false, formoptions: { elmsuffix: ' *' }, cellattr: futureMonthattr, formatter: CCDataformatter },
                    { name: 'LEOKAStatus', index: 'LEOKAStatus', width: 20, editable: false, formoptions: { elmsuffix: ' *' }, cellattr: futureMonthattr, formatter: CCDataformatter },
                    { name: 'ASREArrestStatus', index: 'ASREArrestStatus', width: 20, editable: false, formoptions: { elmsuffix: ' *' }, cellattr: futureMonthattr, formatter: CCDataformatter },
                    { name: 'ASREVictimStatus', index: 'ASREVictimStatus', width: 20, editable: false, formoptions: { elmsuffix: ' *' }, cellattr: futureMonthattr, formatter: CCDataformatter },
                    { name: 'ArsonStatus', index: 'ArsonStatus', width: 20, editable: false, formoptions: { elmsuffix: ' *' }, cellattr: futureMonthattr, formatter: CCDataformatter },
                    { name: 'HumanTraffickingStatus', index: 'HumanTraffickingStatus', width: 20, editable: false, formoptions: { elmsuffix: ' *' }, cellattr: futureMonthattr, formatter: CCDataformatter },
                    { name: 'PersonsChargedStatus', index: 'PersonsChargedStatus', width: 20, editable: false, formoptions: { elmsuffix: ' *' }, cellattr: futureMonthattr, formatter: CCDataformatter },
                    { name: 'ZeroReport', index: 'ZeroReport', width: 20, editable: false, formoptions: { elmsuffix: ' *' }, cellattr: futureMonthattr, formatter: quickLinkformatter },
                    { name: 'IsCollegeCampus', index: 'IsCollegeCampus', hidden: true, width: 5, editable: false, formoptions: { elmsuffix: ' *' }, cellattr: '', formatter: '' },
                ],
                rowNum: 12,
                rowList: [12, 24],
                pager: pager_selector,
                toppager: true,
                cloneToTop: true,
                sortname: 'AgencyName',
                viewrecords: true,
                sortorder: 'asc',
                multiselect: false,
                emptyrecords: 'No Records Found',
                altRows: false,
                multiboxonly: false,
                loadComplete: function (data) {
                    var table = this;
                    var notes = "";
                    $('#load_SummaryGrid').hide()
                    setTimeout(function () { updatePagerIcons(table); }, 0);
                    document.getElementById('yearLabel').innerHTML = "<span>Report Year: " + $('#Year').val() + "</span>";
                    notes = notes + "<span style='color:black; font-weight:700;'>Key: Categories : Sub Categories</span><br/><span style='color:black; font-weight:700;'>Categories: </span><span style=\"color: green !important; font-weight:500;\">Submitted</span>: Agency Submitted the return and the return is accepted. | <span style='color: #0745f2!important; font-weight: 500;'>Re-Submission Errored</span>: Re-submission errored-one version already exists. |  <span style='color: red !important;font-weight:500;'>Errored</span>: Agency submitted the return and the submission failed.<br/><span style=\"color: green !important; font-weight:500;\">UI Submission of SRS (Zero) Return</span>: SRS Return or the Zero report for the month submitted via UI.<br/><span style='color:black; font-weight:700;'>Sub-Categories: </span><span style='color: red !important;font-weight:500;'>Not Matching</span>: Numbers do not match with Return A (for returns Suppl. Return A, SHR, LEOKA, Arson, HT) and with ASRE (for Persons Charged). |  <span style='color: red !important;font-weight:500;'>Return Required</span>: Return should be submitted as numbers do not match with Return A (for returns Suppl. Return A, SHR, LEOKA, Arson, HT) and with ASRE (for Persons Charged)."
                    document.getElementById('SummaryGridNote').innerHTML = notes;
                },
                loadError: function (xhr, status, error) {
                    console.log("Error loading Summary Return Status Grid: " + error);
                },
                afterInsertRow: function (rowid, rowData, rowElem) {
                    var cols = "ReturnA,SupplReturnA,Homicide,LEOKA,ASREArrest,ASREVictim,Arson,HumanTrafficking,PersonsCharged,ZeroReport";
                    var _grid = $(returnStatus_selector);
                    cols.split(',').forEach(function (col) {
                        if (rowData[col] == "") {
                            //rowData[col] = "";
                            _grid.jqGrid('setCell', rowid, col, "", { 'background-color': 'grey', 'background-image': 'none' });
                        }
                    });
                }
            });
            $(window).triggerHandler('resize.jqGrid');//trigger window resize to make the grid get the correct size

        });

    },
    GetURL: function () {
        SummaryReturnStatus.SetParameterValues();
        return applicationBaseURL + 'SRSReport/SubmissionReturnStatusReport?reportType=' + reportType + '&reportYear=' + SRSreportyear + '&reportIDs=' + SRSagencyIDs;
    },
    GetDownloadURL: function () {
        SummaryReturnStatus.SetParameterValues();
        return applicationBaseURL + 'SRSReport/DownloadSubmissionReturnStatusReport?reportType=' + reportType + '&reportYear=' + SRSreportyear + '&reportIDs=' + SRSagencyIDs;
    },
    SetParameterValues: function () {
        SRSreportyear = $('#Year').val();
        SRSagencyIDs = $('#AgencyByReportBy').val() || "-1";        
        reportType = $('#ReportBy').val();
    },
    RefreshReturnStatusGrid: function () {
        //this.SetParameterValues();
        //$('#AgencyORINameLabel').val(yr);
        var StatusUrl = SummaryReturnStatus.GetURL(); //applicationURL + 'SubmissionReturnStatusReport?reportYear=' + SRSreportyear + '&agencyIDs=' + SRSagencyIDs + '&isCurrent=false';
        $(returnStatus_selector).jqGrid('setGridParam', { url: StatusUrl }).trigger('reloadGrid');
    }

}

$(document).ready(function () {
    $(".ExportToExcel").click(function () {
        if (pageViewID == 464) {
            location.href = SummaryReturnStatus.GetDownloadURL();
        }
        else {
            location.href = IncidentGrid.GetDownloadURL();
        }
    });

    if (typeof dateAndMonthYearControls === "undefined") {
        dateAndMonthYearControls = "";
    }
    if (typeof lv_IsPublicPortal === "undefined") {
        lv_IsPublicPortal = "";
    }
   
    if (lv_IsPublicPortal == "True" && dateAndMonthYearControls != "") {
        $(dateAndMonthYearControls).blur(function () {
            if (typeof dtCtrl_startDate === "undefined") {
                dtCtrl_startDate = "";
            }
            if (typeof dtCtrl_endDate === "undefined") {
                dtCtrl_endDate = "";
            }
            var lv_StartYear = parseInt(dtCtrl_startDate);
            var lv_EndYaer = parseInt(dtCtrl_endDate);
            if (lv_StartYear > 0 && lv_EndYaer > 0) {
            var year = 0;

            var date = $(this).val() != "" ? $(this).data('datepicker').getDate() : null;
            if (date == null) {
                var unformaldate = $(this).val()
                year = unformaldate != "" ? parseInt(unformaldate.substring(unformaldate.length - 4, unformaldate.length)) : 0;
            }
            else {
                year = $(this).data('datepicker').getDate().getFullYear();
            }

                if (year > 0 && !(year >= lv_StartYear && year <= lv_EndYaer)) {
                    $(this).data('datepicker').setDate(null);
                }
            }
        });
    }

    //$("#gridSize").change(function () {
    //    var value = $(this).val();
    //    ChangeGridSize(value);
    //    Resizegrid();
    //});
});
var Months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
function futureMonthattr(rowId, val, rawObject, cm, rdata) {
        
    var attr = ' id="' + cm.name + rowId + '"';
    if (rawObject[14] == "False") {
        attr = attr + ' style="background-color: #c4c2c2;"';
    }
    else if (Months.indexOf(rawObject[1]) > -1 && (new Date().getMonth() < Months.indexOf(rawObject[1]) && SRSreportyear == new Date().getFullYear())) {
        attr = attr + ' style="background-color: grey;"';
    }
    else if (rawObject[13] == "True" && cm.name != "ReturnAStatus" && cm.name != "ZeroReport" && rawObject[12] == "-") {
        attr = attr + ' style="background-color: grey;"';
    }    
    return attr;
}
function quickLinkformatter(cellvalue, options, rowObject) {
    if (rowObject[3] == "UI" && cellvalue != "-")
        return "<span style=\"color: green !important; font-weight:500; \">" + cellvalue + "</span>";
    else if (cellvalue == 'Errored')
        return "<span title=\"Agency submitted the return and the submission failed\" style=\"color: red !important;font-weight:500;\">" + cellvalue + "</span>";
    else if (cellvalue.indexOf('Required') > -1)
        return "<span title=\"Agency submission missing for this return.\" style=\"color: red !important;font-weight:500;\">" + cellvalue + "</span>";
    else if (cellvalue.indexOf('Not Matching') > -1)
        return "<span title=\"One version of the return data already exists but does not match the parent return (Return A OR ASRE Arrest)\" style=\"color: red !important;font-weight:500;\">" + cellvalue + "</span>";
    else if (cellvalue == 'Re-Submission Errored')
        return "<span title=\"Re-submission errored - one version already exists\" style=\"color: #0745f2 !important; font-weight:500;\">" + cellvalue + "</span>";
    else if (cellvalue == 'Submitted' || cellvalue.indexOf('UI Submission') > -1)
        return "<span title=\"Agency Submitted the return and the return is accepted\" style=\"color: green !important; font-weight:500;\">" + cellvalue + "</span>";    
    else if (cellvalue == "-" && rowObject[14] == 'False')
        return "InActive";
    else if (Months.indexOf(rowObject[1]) > -1 && (new Date().getMonth() < Months.indexOf(rowObject[1]) && SRSreportyear == new Date().getFullYear()))
        return "";
    else
        return cellvalue;
}
function CCDataformatter(cellvalue, options, rowObject) {
    if (rowObject[13] == "True" && rowObject[12] == "-") {
        return "";
    }
    else {
        if (rowObject[3] == "UI" && cellvalue != "-")
            return "<span style=\"color: green !important; font-weight:500; \">" + cellvalue + "</span>";
        else if (cellvalue == 'Errored')
            return "<span title=\"Agency submitted the return and the submission failed\" style=\"color: red !important;font-weight:500;\">" + cellvalue + "</span>";
        else if (cellvalue.indexOf('Required') > -1)
            return "<span title=\"Agency submission missing for this return.\" style=\"color: red !important;font-weight:500;\">" + cellvalue + "</span>";
        else if (cellvalue.indexOf('Not Matching') > -1)
            return "<span title=\"One version of the return data already exists but does not match the parent return (Return A OR ASRE Arrest)\" style=\"color: red !important;font-weight:500;\">" + cellvalue + "</span>";
        else if (cellvalue == 'Re-Submission Errored')
            return "<span title=\"Re-submission errored - one version already exists\" style=\"color: #0745f2 !important; font-weight:500;\">" + cellvalue + "</span>";
        else if (cellvalue == 'Submitted' || cellvalue.indexOf('UI Submission') > -1)
            return "<span title=\"Agency Submitted the return and the return is accepted\" style=\"color: green !important; font-weight:500;\">" + cellvalue + "</span>";
        else if (Months.indexOf(rowObject[1]) > -1 && (new Date().getMonth() < Months.indexOf(rowObject[1]) && SRSreportyear == new Date().getFullYear()))
            return "";
        else
            return cellvalue;
    }
}
jQuery(function ($) {

    /*global jQuery */
    (function ($) {
        "use strict";
        /*global $ */
        /*jslint plusplus: true */
        $.jgrid.extend({
            setColWidth: function (iCol, newWidth, adjustGridWidth) {
                return this.each(function () {
                    var $self = $(this), grid = this.grid, p = this.p, colName, colModel = p.colModel, i, nCol;
                    if (typeof iCol === "string") {
                        // the first parametrer is column name instead of index
                        colName = iCol;
                        for (i = 0, nCol = colModel.length; i < nCol; i++) {
                            if (colModel[i].name === colName) {
                                iCol = i;
                                break;
                            }
                        }
                        if (i >= nCol) {
                            return; // error: non-existing column name specified as the first parameter
                        }
                    } else if (typeof iCol !== "number") {
                        return; // error: wrong parameters
                    }
                    grid.resizing = { idx: iCol };
                    grid.headers[iCol].newWidth = newWidth;
                    grid.newWidth = p.tblwidth + newWidth - grid.headers[iCol].width;
                    grid.dragEnd();   // adjust column width
                    if (adjustGridWidth !== false) {
                        $self.jqGrid("setGridWidth", grid.newWidth, false); // adjust grid width too
                    }
                });
            }
        });
    }(jQuery));
});