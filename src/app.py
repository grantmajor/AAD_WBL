from __future__ import annotations

from datetime import date

import pandas as pd
import plotly.express as px
from dash import Dash, Input, Output, dcc, html

from dashboard_queries import (
    get_latest_pipeline_run,
    get_question_catalog,
    get_question_distribution,
    get_response_summary,
    get_surveys,
)


app = Dash(__name__, suppress_callback_exceptions=True)
app.title = "Survey Insights"


def date_value(value: str | None) -> date | None:
    return pd.to_datetime(value).date() if value else None


def blank_figure(title: str) -> dict:
    figure = px.scatter(title=title)
    figure.update_layout(template="plotly_white", xaxis_visible=False, yaxis_visible=False)
    return figure


def survey_options() -> list[dict[str, str]]:
    surveys = get_surveys()
    return [
        {"label": row["survey_name"] or row["survey_id"], "value": row["survey_id"]}
        for _, row in surveys.iterrows()
    ]


SURVEY_OPTIONS = survey_options()
INITIAL_SURVEY = SURVEY_OPTIONS[0]["value"] if SURVEY_OPTIONS else None

CARD_STYLE = {
    "background": "white",
    "borderRadius": "10px",
    "padding": "1rem",
    "boxShadow": "0 1px 5px rgba(0,0,0,.12)",
}

app.layout = html.Div(
    [
        html.H1("Survey Insights"),
        html.P("Explore response volume, completion, geography, and question-level results."),
        html.Div(
            [
                html.Div(
                    [html.Label("Survey"), dcc.Dropdown(
                        id="survey-dropdown", options=SURVEY_OPTIONS,
                        value=INITIAL_SURVEY, clearable=False,
                    )],
                    style={"flex": "2"},
                ),
                html.Div(
                    [html.Label("Response dates"), dcc.DatePickerRange(
                        id="date-range", display_format="YYYY-MM-DD", clearable=True,
                    )],
                    style={"flex": "1"},
                ),
            ],
            style={"display": "flex", "gap": "1rem", "marginBottom": "1rem"},
        ),
        html.Div(id="pipeline-status", style={"marginBottom": "1rem", "color": "#555"}),
        dcc.Tabs(
            id="dashboard-tabs",
            value="overview",
            children=[
                dcc.Tab(label="Overview", value="overview"),
                dcc.Tab(label="Geography", value="geography"),
                dcc.Tab(label="Question insights", value="questions"),
            ],
        ),
        html.Div(id="tab-content"),
    ],
    style={"maxWidth": "1250px", "margin": "2rem auto", "fontFamily": "Arial"},
)


def status_text(survey_id: str | None) -> str:
    if not survey_id:
        return "No survey selected."
    runs = get_latest_pipeline_run(survey_id)
    if runs.empty:
        return "No pipeline run has been recorded."
    run = runs.iloc[0]
    status = str(run["status"]).upper()
    timestamp = run["completed_at"]
    if pd.isna(timestamp):
        return f"Latest pipeline run: {status}"
    return f"Latest pipeline run: {status} — {pd.to_datetime(timestamp):%Y-%m-%d %H:%M}"


def overview_layout() -> html.Div:
    return html.Div(
        [
            html.Div(
                [
                    html.Div([html.Small("Responses"), html.H2(id="response-kpi")], style=CARD_STYLE),
                    html.Div([html.Small("Completed"), html.H2(id="completed-kpi")], style=CARD_STYLE),
                    html.Div([html.Small("Completion rate"), html.H2(id="completion-kpi")], style=CARD_STYLE),
                    html.Div([html.Small("Average duration"), html.H2(id="duration-kpi")], style=CARD_STYLE),
                ],
                style={"display": "grid", "gridTemplateColumns": "repeat(4, 1fr)", "gap": "1rem"},
            ),
            dcc.Graph(id="response-trend"),
            html.Div(id="overview-message"),
        ],
        style={"paddingTop": "1rem"},
    )


def geography_layout() -> html.Div:
    return html.Div(
        [
            html.H3("Geography draft"),
            html.P("Choose a state-related question. Valid two-letter state answers are shown on the map; other values appear in the table."),
            dcc.Dropdown(id="geo-question-dropdown", placeholder="Select a state question", clearable=False),
            dcc.Graph(id="state-map"),
            html.Div(id="geo-message"),
        ],
        style={"paddingTop": "1rem"},
    )


def questions_layout() -> html.Div:
    return html.Div(
        [
            html.H3("Question insights"),
            dcc.Dropdown(id="insight-question-dropdown", placeholder="Search or select a question", clearable=False),
            dcc.Graph(id="question-chart"),
            html.Div(id="question-message"),
        ],
        style={"paddingTop": "1rem"},
    )


@app.callback(Output("tab-content", "children"), Input("dashboard-tabs", "value"))
def render_tab(tab: str):
    return {"overview": overview_layout, "geography": geography_layout, "questions": questions_layout}.get(tab, overview_layout)()


@app.callback(Output("pipeline-status", "children"), Input("survey-dropdown", "value"))
def update_status(survey_id):
    return status_text(survey_id)


@app.callback(
    Output("response-kpi", "children"), Output("completed-kpi", "children"),
    Output("completion-kpi", "children"), Output("duration-kpi", "children"),
    Output("response-trend", "figure"), Output("overview-message", "children"),
    Input("survey-dropdown", "value"), Input("date-range", "start_date"), Input("date-range", "end_date"),
)
def update_overview(survey_id, start_date, end_date):
    empty = blank_figure("No response data")
    if not survey_id:
        return "—", "—", "—", "—", empty, "No survey is available."
    summary = get_response_summary(survey_id, date_value(start_date), date_value(end_date))
    if summary.empty:
        return "0", "0", "—", "—", empty, "No responses match the selected filters."
    total = int(summary["response_count"].sum())
    completed = int(summary["completed_count"].sum())
    durations = summary["average_duration_seconds"].dropna()
    avg_duration = durations.mean() if not durations.empty else None
    figure = px.line(summary, x="response_date", y=["response_count", "completed_count"], markers=True, title="Responses over time")
    figure.update_layout(template="plotly_white", legend_title_text="")
    return (
        f"{total:,}", f"{completed:,}", f"{completed / total:.1%}" if total else "—",
        f"{avg_duration:.1f} sec" if avg_duration is not None else "—", figure, "",
    )


def question_options(survey_id: str | None, geographic: bool = False):
    if not survey_id:
        return []
    catalog = get_question_catalog(survey_id)
    if geographic:
        mask = catalog.apply(lambda r: any(x in f"{r['export_tag']} {r['question_text']}".lower() for x in ["state", "province"]), axis=1)
        catalog = catalog[mask]
    return [
        {"label": row["question_text"] or row["export_tag"], "value": row["export_tag"]}
        for _, row in catalog.iterrows()
    ]


@app.callback(
    Output("insight-question-dropdown", "options"), Output("insight-question-dropdown", "value"),
    Input("survey-dropdown", "value"),
)
def load_insight_questions(survey_id):
    options = question_options(survey_id)
    return options, options[0]["value"] if options else None


@app.callback(
    Output("geo-question-dropdown", "options"), Output("geo-question-dropdown", "value"),
    Input("survey-dropdown", "value"),
)
def load_geo_questions(survey_id):
    options = question_options(survey_id, geographic=True)
    return options, options[0]["value"] if options else None


def question_figure(summary: pd.DataFrame, export_tag: str):
    if summary.empty:
        return blank_figure("No answers for this question")
    question_text = summary["question_text"].iloc[0] or export_tag
    values = summary["answer_value"].astype(str)
    is_state = values.str.fullmatch(r"[A-Za-z]{2}").all() and values.str.upper().isin({
        "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY"
    }).all()
    if is_state:
        figure = px.choropleth(summary.assign(state=values.str.upper()), locations="state", locationmode="USA-states", color="answer_count", scope="usa", hover_name="state", title=question_text, color_continuous_scale="Blues")
    else:
        figure = px.bar(summary.sort_values("answer_count"), x="answer_count", y="answer_value", orientation="h", title=question_text, labels={"answer_count": "Responses", "answer_value": "Answer"})
    figure.update_layout(template="plotly_white", margin={"l": 30, "r": 20, "t": 60, "b": 30})
    return figure


@app.callback(
    Output("question-chart", "figure"), Output("question-message", "children"),
    Input("insight-question-dropdown", "value"), Input("survey-dropdown", "value"),
    Input("date-range", "start_date"), Input("date-range", "end_date"),
)
def update_question_chart(export_tag, survey_id, start_date, end_date):
    if not survey_id or not export_tag:
        return blank_figure("Select a question"), ""
    summary = get_question_distribution(survey_id, export_tag, date_value(start_date), date_value(end_date))
    if summary.empty:
        return blank_figure("No answers for this question"), "No answers match the selected filters."
    return question_figure(summary, export_tag), ""


@app.callback(
    Output("state-map", "figure"), Output("geo-message", "children"),
    Input("geo-question-dropdown", "value"), Input("survey-dropdown", "value"),
    Input("date-range", "start_date"), Input("date-range", "end_date"),
)
def update_state_map(export_tag, survey_id, start_date, end_date):
    if not survey_id or not export_tag:
        return blank_figure("Select a geographic question"), "No state question is available."
    summary = get_question_distribution(survey_id, export_tag, date_value(start_date), date_value(end_date))
    if summary.empty:
        return blank_figure("No geographic data"), "No answers match the selected filters."
    values = summary["answer_value"].astype(str).str.upper()
    states = {"AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY"}
    mapped = summary[values.isin(states)].copy()
    if mapped.empty:
        return blank_figure("Answers are not state abbreviations"), "This question does not contain two-letter US state answers."
    mapped["state"] = values[values.isin(states)]
    figure = px.choropleth(mapped, locations="state", locationmode="USA-states", color="answer_count", scope="usa", hover_name="state", title=summary["question_text"].iloc[0], color_continuous_scale="Blues")
    figure.update_layout(template="plotly_white")
    return figure, ""


if __name__ == "__main__":
    app.run(debug=True)
