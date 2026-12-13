"""Tests for PDF export functionality."""

import pytest
import pandas as pd
from datetime import datetime

from app.ui.pdf_export import (
    build_cost_of_living_report,
    build_commodity_trends_report,
    build_household_purchasing_power_report,
    build_regional_comparison_report,
    build_forecast_report,
    build_report_data,
    get_report_data,
    _generate_filename,
    generate_pdf_report,
    _format_peso,
    _format_number,
    _format_pct,
    _make_table,
)


class TestFormatFunctions:
    def test_format_peso(self):
        assert _format_peso(1234.56) == "₱1,234.56"
        assert _format_peso(0) == "₱0.00"
        assert _format_peso(None) == "–"

    def test_format_number(self):
        assert _format_number(1234.567, 2) == "1,234.57"
        assert _format_number(1000, 0) == "1,000"
        assert _format_number(None) == "–"

    def test_format_pct(self):
        assert _format_pct(5.5) == "+5.5%"
        assert _format_pct(-2.3) == "-2.3%"
        assert _format_pct(0) == "+0.0%"
        assert _format_pct(None) == "–"

    def test_make_table(self):
        data = [["Col1", "Col2"], ["A", 1], ["B", 2]]
        table = _make_table(data)
        assert table is not None
        assert len(table._cellvalues) == 3


class TestFilenameGeneration:
    def test_generate_filename(self):
        filename = _generate_filename("Cost-of-Living Summary", "Philippines (national)", "Jan_2026")
        assert filename == "PresyoPH_cost_of_living_summary_philippines_national_Jan_2026.pdf"

    def test_generate_filename_special_chars(self):
        filename = _generate_filename("Commodity Price Trends", "National Capital Region (NCR)", "Dec_2025")
        assert "national_capital_region_ncr" in filename.lower()
        assert filename.endswith(".pdf")


class TestReportBuilders:
    @pytest.fixture
    def sample_month(self):
        return pd.Timestamp("2026-11-01")

    @pytest.fixture
    def sample_area(self):
        return "PHILIPPINES"

    def test_build_cost_of_living_report(self, sample_month, sample_area):
        report = build_cost_of_living_report(sample_month, sample_area)
        assert report["kind"] == "Cost-of-Living Summary"
        assert report["scope"] == "Philippines (national)"
        assert "overview" in report
        assert "findings" in report
        assert "table" in report
        assert "implications" in report
        assert "limitations" in report
        assert len(report["findings"]) > 0
        assert len(report["table"]) > 1  # header + data rows

    def test_build_commodity_trends_report(self, sample_month, sample_area):
        report = build_commodity_trends_report(sample_month, sample_area)
        assert report["kind"] == "Commodity Price Trends"
        assert "overview" in report
        assert "findings" in report
        assert "table" in report
        assert "implications" in report
        assert "limitations" in report
        assert "CPI measures" in report["overview"] or "relative price changes" in report["overview"]

    def test_build_household_purchasing_power_report(self, sample_month, sample_area):
        report = build_household_purchasing_power_report(sample_month, sample_area)
        assert report["kind"] == "Household Purchasing Power"
        assert "overview" in report
        assert "findings" in report
        assert "table" in report
        assert "implications" in report
        assert "limitations" in report
        assert "FIES is a 2023 snapshot" in report["overview"]

    def test_build_regional_comparison_report(self, sample_month, sample_area):
        report = build_regional_comparison_report(sample_month, sample_area)
        assert report["kind"] == "Regional Comparison"
        assert report["scope"] == "All regions"
        assert "overview" in report
        assert "findings" in report
        assert "table" in report
        assert "implications" in report
        assert "limitations" in report
        # Overview contains HTML tags, check for key phrase without tags
        assert "higher CPI" in report["overview"]
        assert "does not necessarily mean" in report["overview"].replace("<b>", "").replace("</b>", "")

    def test_build_forecast_report(self, sample_month, sample_area):
        report = build_forecast_report(sample_month, sample_area)
        assert report["kind"] == "CPI Forecast and Model Results"
        assert report["scope"] == "Philippines (national)"
        assert report["coverage"] == "Next 12 months"
        assert "overview" in report
        assert "findings" in report
        assert "table" in report
        assert "implications" in report
        assert "limitations" in report
        assert "Forecast uncertainty" in report["overview"]


class TestReportDataGeneration:
    @pytest.fixture
    def sample_month(self):
        return pd.Timestamp("2026-11-01")

    @pytest.fixture
    def sample_area(self):
        return "PHILIPPINES"

    def test_get_report_data_all_types(self, sample_month, sample_area):
        for kind in [
            "Cost-of-Living Summary",
            "Commodity Price Trends",
            "Household Purchasing Power",
            "Regional Comparison",
            "CPI Forecast and Model Results",
        ]:
            report = get_report_data(kind, sample_month, sample_area)
            assert report["kind"] == kind
            assert "pdf_data" not in report  # pdf_data is added by generate_pdf_report
            assert "overview" in report
            assert "findings" in report
            assert "table" in report

    def test_build_report_data_returns_pdf_bytes(self, sample_month, sample_area):
        for kind in [
            "Cost-of-Living Summary",
            "Commodity Price Trends",
            "Household Purchasing Power",
            "Regional Comparison",
            "CPI Forecast and Model Results",
        ]:
            pdf_bytes = build_report_data(kind, sample_month, sample_area)
            assert isinstance(pdf_bytes, bytes)
            assert len(pdf_bytes) > 100
            assert pdf_bytes[:4] == b"%PDF"

    def test_build_report_data_invalid_type(self, sample_month, sample_area):
        with pytest.raises(ValueError):
            build_report_data("Invalid Report Type", sample_month, sample_area)
        with pytest.raises(ValueError):
            get_report_data("Invalid Report Type", sample_month, sample_area)


class TestPDFGeneration:
    @pytest.fixture
    def sample_month(self):
        return pd.Timestamp("2026-11-01")

    @pytest.fixture
    def sample_area(self):
        return "PHILIPPINES"

    def test_generate_pdf_report_cost_of_living(self, sample_month, sample_area):
        report_data = build_cost_of_living_report(sample_month, sample_area)
        pdf_bytes = generate_pdf_report(report_data)
        assert pdf_bytes is not None
        assert len(pdf_bytes) > 0
        assert pdf_bytes[:4] == b"%PDF"  # PDF magic number

    def test_generate_pdf_report_commodity_trends(self, sample_month, sample_area):
        report_data = build_commodity_trends_report(sample_month, sample_area)
        pdf_bytes = generate_pdf_report(report_data)
        assert pdf_bytes is not None
        assert len(pdf_bytes) > 0
        assert pdf_bytes[:4] == b"%PDF"

    def test_generate_pdf_report_household_purchasing_power(self, sample_month, sample_area):
        report_data = build_household_purchasing_power_report(sample_month, sample_area)
        pdf_bytes = generate_pdf_report(report_data)
        assert pdf_bytes is not None
        assert len(pdf_bytes) > 0
        assert pdf_bytes[:4] == b"%PDF"

    def test_generate_pdf_report_regional_comparison(self, sample_month, sample_area):
        report_data = build_regional_comparison_report(sample_month, sample_area)
        pdf_bytes = generate_pdf_report(report_data)
        assert pdf_bytes is not None
        assert len(pdf_bytes) > 0
        assert pdf_bytes[:4] == b"%PDF"

    def test_generate_pdf_report_forecast(self, sample_month, sample_area):
        report_data = build_forecast_report(sample_month, sample_area)
        pdf_bytes = generate_pdf_report(report_data)
        assert pdf_bytes is not None
        assert len(pdf_bytes) > 0
        assert pdf_bytes[:4] == b"%PDF"


class TestTableStructure:
    @pytest.fixture
    def sample_month(self):
        return pd.Timestamp("2026-11-01")

    @pytest.fixture
    def sample_area(self):
        return "PHILIPPINES"

    def test_cost_of_living_table_columns(self, sample_month, sample_area):
        report = build_cost_of_living_report(sample_month, sample_area)
        table = report["table"]
        assert table[0] == ["Category", "CPI (2018=100)", "Inflation, year on year (%)", "Change vs previous month (%)"]
        assert len(table) == 14  # header + 13 categories

    def test_commodity_trends_table_columns(self, sample_month, sample_area):
        report = build_commodity_trends_report(sample_month, sample_area)
        table = report["table"]
        assert table[0] == ["Category", "CPI (2018=100)", "6-month change (%)", "Inflation, year on year (%)"]
        assert len(table) == 14

    def test_household_purchasing_power_table_columns(self, sample_month, sample_area):
        report = build_household_purchasing_power_report(sample_month, sample_area)
        table = report["table"]
        assert table[0] == ["Income level", "Income (thousand pesos)", "Expenditure (thousand pesos)", "Savings (thousand pesos)", "Savings rate (%)"]
        assert len(table) == 11  # header + 10 deciles (excludes "All Income Groups")

    def test_regional_comparison_table_columns(self, sample_month, sample_area):
        report = build_regional_comparison_report(sample_month, sample_area)
        table = report["table"]
        assert "Region" in table[0]
        assert "CPI" in table[0]
        assert "Inflation" in table[0]
        assert "Purchasing power" in table[0]
        assert len(table) == 19  # header + 18 regions

    def test_forecast_table_columns(self, sample_month, sample_area):
        report = build_forecast_report(sample_month, sample_area)
        table = report["table"]
        assert table[0] == ["Month", "CPI", "Inflation", "Purchasing power"]
        assert len(table) == 13  # header + 12 months


class TestDataConsistency:
    @pytest.fixture
    def sample_month(self):
        return pd.Timestamp("2026-11-01")

    @pytest.fixture
    def sample_area(self):
        return "PHILIPPINES"

    def test_findings_not_empty(self, sample_month, sample_area):
        for builder in [
            build_cost_of_living_report,
            build_commodity_trends_report,
            build_household_purchasing_power_report,
            build_regional_comparison_report,
            build_forecast_report,
        ]:
            report = builder(sample_month, sample_area)
            assert len(report["findings"]) > 0
            for finding in report["findings"]:
                assert len(finding) > 10  # meaningful content

    def test_implications_not_empty(self, sample_month, sample_area):
        for builder in [
            build_cost_of_living_report,
            build_commodity_trends_report,
            build_household_purchasing_power_report,
            build_regional_comparison_report,
            build_forecast_report,
        ]:
            report = builder(sample_month, sample_area)
            assert len(report["implications"]) > 0

    def test_limitations_not_empty(self, sample_month, sample_area):
        for builder in [
            build_cost_of_living_report,
            build_commodity_trends_report,
            build_household_purchasing_power_report,
            build_regional_comparison_report,
            build_forecast_report,
        ]:
            report = builder(sample_month, sample_area)
            assert len(report["limitations"]) > 0

    def test_overview_mentions_key_indicators(self, sample_month, sample_area):
        report = build_cost_of_living_report(sample_month, sample_area)
        overview = report["overview"]
        assert "CPI" in overview
        assert "inflation" in overview.lower()
        assert "purchasing power" in overview.lower() or "peso" in overview.lower()

    def test_forecast_disclaimer_in_forecast_report(self, sample_month, sample_area):
        report = build_forecast_report(sample_month, sample_area)
        # Forecast disclaimer is in limitations or overview
        all_text = report["overview"] + " " + " ".join(report["limitations"])
        assert "forecast" in all_text.lower()
        assert "uncertainty" in all_text.lower() or "statistical estimates" in all_text.lower()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])