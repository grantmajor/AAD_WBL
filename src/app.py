from __future__ import annotations

"""Bare-bones dean-level reporting dashboard built with Dash.

This version intentionally avoids:
- external CSS
- dataclasses
- preset theme objects

The goal is to keep the frontend easy to read and easy to restyle later.
All layout styling is limited to small inline style dictionaries, while the
charts rely on Plotly defaults so color decisions can be added later.
"""

from datetime import date
from typing import Any, Sequence

import pandas as pd
import plotly.express as px
from dash import Dash, Input, Output, dcc, html
from dash.development.base_component import Component
from plotly.graph_objects import Figure

from dashboard_queries import (
    get_geography_candidates,
    get_latest_pipeline_run,
    get_question_catalog,
    get_question_distribution,
    get_response_summary,
    get_surveys,
)


app: Dash = Dash(__name__)
app.title = "Dean Insights"


def normalize_date(value: str | None) -> date | None:
    """Convert a Dash date picker string into a ``date`` object."""

    if not value:
        return None
    return date.fromisoformat(value)


def clean_text(value: Any) -> str | None:
    """Return a stripped string value, or ``None`` for null and blank values."""

    if value is None or pd.isna(value):
        return None

    text_value: str = str(value).strip()
    if not text_value:
        return None

    return text_value


def first_value(frame: pd.DataFrame, column: str) -> str | None:
    """Return the first non-empty string value from a DataFrame column."""

    if frame.empty or column not in frame.columns:
        return None

    for value in frame[column]:
        cleaned_value: str | None = clean_text(value)
        if cleaned_value is not None:
            return cleaned_value

    return None


def build_select_options(
    frame: pd.DataFrame,
    value_column: str,
    label_column: str,
    fallback_label_column: str | None = None,
) -> list[dict[str, str]]:
    """Convert a DataFrame into Dash dropdown options."""

    if frame.empty or value_column not in frame.columns:
        return []

    options: list[dict[str, str]] = []

    for _, row in frame.iterrows():
        option_value: str | None = clean_text(row.get(value_column))
        if option_value is None:
            continue

        option_label: str | None = clean_text(row.get(label_column))
        if option_label is None and fallback_label_column is not None:
            option_label = clean_text(row.get(fallback_label_column))
        if option_label is None:
            option_label = option_value

        options.append({"label": option_label, "value": option_value})

    return options


def format_number(value: float | int | None, decimals: int = 0) -> str:
    """Format numeric values for KPI display."""

    if value is None or pd.isna(value):
        return "—"

    if decimals == 0:
        return f"{int(round(float(value))):,}"
    return f"{float(value):,.{decimals}f}"


def summarize_response_data(frame: pd.DataFrame) -> dict[str, float]:
    """Compute KPI metrics from the response summary query."""

    if frame.empty:
        return {
            "responses": 0.0,
            "completed": 0.0,
            "completion_rate": 0.0,
            "average_duration": 0.0,
        }

    responses: float = float(frame["response_count"].sum())
    completed: float = float(frame["completed_count"].sum())
    completion_rate: float = completed / responses if responses > 0 else 0.0

    duration_series: pd.Series = frame["average_duration_seconds"].dropna()
    average_duration: float = float(duration_series.mean()) if not duration_series.empty else 0.0

    return {
        "responses": responses,
        "completed": completed,
        "completion_rate": completion_rate,
        "average_duration": average_duration,
    }


def build_kpi_card(title: str, value: str, subtitle: str) -> html.Div:
    """Create a compact KPI card with minimal inline styling."""

    return html.Div(
        [
            html.Div(title, style={"fontSize": "12px", "fontWeight": "600", "marginBottom": "8px"}),
            html.Div(value, style={"fontSize": "28px", "fontWeight": "700", "marginBottom": "6px"}),
            html.Div(subtitle, style={"fontSize": "12px"}),
        ],
        style={
            "border": "1px solid",
            "borderRadius": "8px",
            "padding": "16px",
            "minHeight": "120px",
        },
    )


def build_table(columns: Sequence[str], rows: list[dict[str, Any]]) -> html.Table:
    """Render a simple HTML table for answer distributions."""

    header = html.Thead(
        html.Tr([html.Th(column, style={"textAlign": "left", "padding": "8px"}) for column in columns])
    )

    body_rows: list[html.Tr] = []
    for row in rows:
        cells = [html.Td(row.get(column, ""), style={"padding": "8px"}) for column in columns]
        body_rows.append(html.Tr(cells))

    if not body_rows:
        body_rows = [
            html.Tr(
                [
                    html.Td(
                        "No records found for the selected filters.",
                        colSpan=len(columns),
                        style={"padding": "8px"},
                    )
                ]
            )
        ]

    return html.Table(
        [html.Thead(header.children), html.Tbody(body_rows)],
        style={"width": "100%", "borderCollapse": "collapse", "marginTop": "8px"},
    )


def create_empty_figure(title: str) -> Figure:
    """Create a fallback figure when no data is available."""

    figure: Figure = px.bar(title=title)
    figure.update_layout(
        xaxis={"visible": False},
        yaxis={"visible": False},
        annotations=[
            {
                "text": "No data available",
                "xref": "paper",
                "yref": "paper",
                "x": 0.5,
                "y": 0.5,
                "showarrow": False,
            }
        ],
        margin={"l": 20, "r": 20, "t": 60, "b": 20},
    )
    return figure


def create_response_trend_figure(frame: pd.DataFrame) -> Figure:
    """Build the response-volume trend chart."""

    if frame.empty:
        return create_empty_figure("Responses over time")

    figure: Figure = px.bar(
        frame,
        x="response_date",
        y="response_count",
        title="Responses over time",
        labels={"response_date": "Date", "response_count": "Responses"},
    )
    figure.update_layout(margin={"l": 20, "r": 20, "t": 60, "b": 40})
    return figure


def create_completion_figure(frame: pd.DataFrame) -> Figure:
    """Build the completion-rate chart."""

    if frame.empty:
        return create_empty_figure("Completion rate")

    chart_frame: pd.DataFrame = frame.copy()
    chart_frame["completion_rate"] = chart_frame.apply(
        lambda row: (row["completed_count"] / row["response_count"]) if row["response_count"] else 0.0,
        axis=1,
    )

    figure: Figure = px.line(
        chart_frame,
        x="response_date",
        y="completion_rate",
        title="Completion rate",
        labels={"response_date": "Date", "completion_rate": "Completion rate"},
    )
    figure.update_yaxes(tickformat=".0%")
    figure.update_layout(margin={"l": 20, "r": 20, "t": 60, "b": 40})
    return figure


def create_distribution_figure(frame: pd.DataFrame, export_tag: str | None) -> Figure:
    """Build the answer-distribution chart for the selected question."""

    title: str = "Answer distribution"
    if export_tag:
        title = f"Answer distribution: {export_tag}"

    if frame.empty:
        return create_empty_figure(title)

    chart_frame: pd.DataFrame = frame.copy().sort_values("answer_count", ascending=True)
    figure: Figure = px.bar(
        chart_frame,
        x="answer_count",
        y="answer_value",
        orientation="h",
        title=title,
        labels={"answer_count": "Responses", "answer_value": "Answer"},
    )
    figure.update_layout(margin={"l": 20, "r": 20, "t": 60, "b": 40})
    return figure


def get_default_dates() -> tuple[None, None]:
    """Leave dates unset so historical surveys are not filtered out by default."""

    return None, None


def get_default_survey_id(surveys: pd.DataFrame) -> str | None:
    return first_value(surveys, "survey_id")


def get_default_question_tag(survey_id: str | None) -> str | None:
    if not survey_id:
        return None
    return first_value(get_question_catalog(survey_id), "export_tag")


def load_surveys() -> tuple[pd.DataFrame, str | None]:
    try:
        return get_surveys(), None
    except Exception as exc:
        empty_frame = pd.DataFrame(columns=["survey_id", "survey_name"])
        return empty_frame, f"Unable to load surveys: {exc}"


def build_layout() -> html.Div:
    survey_frame, survey_error = load_surveys()
    survey_options = build_select_options(
        survey_frame,
        value_column="survey_id",
        label_column="survey_name",
        fallback_label_column="survey_id",
    )
    default_survey_id = get_default_survey_id(survey_frame)

    try:
        default_question_tag = get_default_question_tag(default_survey_id)
    except Exception:
        default_question_tag = None

    start_date: str | None
    end_date: str | None
    start_date, end_date = get_default_dates()

    if survey_error:
        status_message = survey_error
    elif not survey_options:
        status_message = "No surveys were returned by the current query."
    else:
        status_message = f"Loaded {len(survey_options)} survey option(s)."

    return html.Div(
        [
            html.H1("Dean-Level Reporting Dashboard"),
            html.Div("Bare-bones frontend for survey metrics and reporting"),
            html.Hr(),
            html.Div(
                status_message,
                style={"marginBottom": "16px", "padding": "12px", "border": "1px solid", "borderRadius": "8px"},
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Label("Survey"),
                            dcc.Dropdown(
                                id="survey-dropdown",
                                options=survey_options,
                                value=default_survey_id,
                                clearable=False,
                                placeholder="Select a survey",
                            ),
                        ],
                        style={"flex": "2"},
                    ),
                    html.Div(
                        [
                            html.Label("Date range"),
                            dcc.DatePickerRange(
                                id="date-range",
                                start_date=start_date,
                                end_date=end_date,
                                display_format="YYYY-MM-DD",
                            ),
                        ],
                        style={"flex": "2"},
                    ),
                    html.Div(
                        [
                            html.Label("Question"),
                            dcc.Dropdown(
                                id="question-dropdown",
                                options=[],
                                value=default_question_tag,
                                clearable=False,
                                placeholder="Select a question",
                            ),
                        ],
                        style={"flex": "3"},
                    ),
                ],
                style={"display": "flex", "gap": "16px", "flexWrap": "wrap", "marginBottom": "20px"},
            ),
            html.Div(
                id="kpi-row",
                style={
                    "display": "grid",
                    "gridTemplateColumns": "repeat(auto-fit, minmax(220px, 1fr))",
                    "gap": "16px",
                    "marginBottom": "20px",
                },
            ),
            html.Div(
                [
                    html.Div(dcc.Graph(id="response-trend-chart"), style={"flex": "1", "minWidth": "320px"}),
                    html.Div(dcc.Graph(id="completion-chart"), style={"flex": "1", "minWidth": "320px"}),
                ],
                style={"display": "flex", "gap": "16px", "flexWrap": "wrap", "marginBottom": "20px"},
            ),
            html.Div(dcc.Graph(id="distribution-chart"), style={"marginBottom": "20px"}),
            html.Div([html.H3("Selected Question Detail"), html.Div(id="question-summary")], style={"marginBottom": "20px"}),
            html.Div([html.H3("Pipeline Status"), html.Div(id="pipeline-status")], style={"marginBottom": "20px"}),
            html.Div([html.H3("Geographic Signals"), html.Div(id="geography-summary")]),
        ],
        style={"padding": "24px", "maxWidth": "1280px", "margin": "0 auto"},
    )


app.layout = build_layout


@app.callback(
    Output("question-dropdown", "options"),
    Output("question-dropdown", "value"),
    Input("survey-dropdown", "value"),
)
def update_question_dropdown(survey_id: str | None) -> tuple[list[dict[str, str]], str | None]:
    if not survey_id:
        return [], None

    question_frame = get_question_catalog(survey_id)
    question_options = build_select_options(
        question_frame,
        value_column="export_tag",
        label_column="question_text",
        fallback_label_column="export_tag",
    )
    return question_options, first_value(question_frame, "export_tag")


@app.callback(
    Output("kpi-row", "children"),
    Output("response-trend-chart", "figure"),
    Output("completion-chart", "figure"),
    Output("distribution-chart", "figure"),
    Output("question-summary", "children"),
    Output("pipeline-status", "children"),
    Output("geography-summary", "children"),
    Input("survey-dropdown", "value"),
    Input("date-range", "start_date"),
    Input("date-range", "end_date"),
    Input("question-dropdown", "value"),
)
def update_dashboard(
    survey_id: str | None,
    start_date_value: str | None,
    end_date_value: str | None,
    export_tag: str | None,
) -> tuple[list[Component], Figure, Figure, Figure, Component, Component, Component]:
    if not survey_id:
        no_survey_figure = create_empty_figure("No survey selected")
        empty_table = build_table(["Answer", "Count", "Percent"], [])
        message = html.Div("Select a survey to begin.")
        return [], no_survey_figure, no_survey_figure, no_survey_figure, empty_table, message, message

    start_date = normalize_date(start_date_value)
    end_date = normalize_date(end_date_value)

    response_frame = get_response_summary(survey_id, start_date, end_date)
    metrics = summarize_response_data(response_frame)

    if export_tag:
        distribution_frame = get_question_distribution(survey_id, export_tag, start_date, end_date)
    else:
        distribution_frame = pd.DataFrame()

    pipeline_frame = get_latest_pipeline_run(survey_id)
    geography_frame = get_geography_candidates(survey_id)

    kpi_cards: list[Component] = [
        build_kpi_card("Total responses", format_number(metrics["responses"]), "Count across the selected date range"),
        build_kpi_card("Completed responses", format_number(metrics["completed"]), "Finished submissions in the selected period"),
        build_kpi_card(
            "Completion rate",
            format_number(metrics["completion_rate"] * 100, decimals=1) + "%",
            "Completed responses divided by all responses",
        ),
        build_kpi_card(
            "Average duration",
            format_number(metrics["average_duration"], decimals=1) + " sec",
            "Mean duration from the daily summary query",
        ),
    ]

    question_rows: list[dict[str, Any]] = []
    if not distribution_frame.empty:
        total_answers = int(distribution_frame["answer_count"].sum())
        for row in distribution_frame.itertuples(index=False):
            percent = row.answer_count / total_answers if total_answers else 0.0
            question_rows.append(
                {
                    "Answer": str(row.answer_value),
                    "Count": format_number(row.answer_count),
                    "Percent": format_number(percent * 100, decimals=1) + "%",
                }
            )

    question_summary = build_table(["Answer", "Count", "Percent"], question_rows)

    if pipeline_frame.empty:
        pipeline_status = html.Div("No pipeline run metadata was found for this survey.")
    else:
        pipeline_row = pipeline_frame.iloc[0]
        pipeline_status = html.Ul(
            [
                html.Li(f"Run ID: {pipeline_row.get('run_id', '—')}"),
                html.Li(f"Status: {pipeline_row.get('status', '—')}"),
                html.Li(f"Started at: {pipeline_row.get('started_at', '—')}"),
                html.Li(f"Completed at: {pipeline_row.get('completed_at', '—')}"),
                html.Li(f"Clean response file: {pipeline_row.get('clean_response_file', '—')}"),
                html.Li(f"Question metadata file: {pipeline_row.get('question_metadata_file', '—')}"),
                html.Li(f"Quality log file: {pipeline_row.get('quality_log_file', '—')}"),
            ]
        )

    if geography_frame.empty:
        geography_summary = html.Div("No geography-related answer candidates were found.")
    else:
        geography_summary = html.Div(
            [
                html.Div(
                    "Questions with geography-like answers available: "
                    f"{format_number(geography_frame['export_tag'].nunique())}"
                ),
                html.Div(
                    "Distinct answer values identified: "
                    f"{format_number(geography_frame['answer_value'].nunique())}"
                ),
            ]
        )

    return (
        kpi_cards,
        create_response_trend_figure(response_frame),
        create_completion_figure(response_frame),
        create_distribution_figure(distribution_frame, export_tag),
        question_summary,
        pipeline_status,
        geography_summary,
    )


if __name__ == "__main__":
    app.run(debug=True)
