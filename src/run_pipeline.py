from pipeline import run_pipeline
from postgres_loader import ingest
import argparse


def main() -> None:
    parser = argparse.ArgumentParser(description="Download and process Qualtrics survey data.")
    parser.add_argument('--survey-id', required=True, help="Qualtrics survey ID, such as SV_5aenseI24akQLY2")
    args = parser.parse_args()


    survey_id = args.survey_id

    paths = run_pipeline(survey_id)

    ingest(
        survey_id=survey_id,
        responses_path=paths['responses'],
        questions_path=paths['questions'],
        choices_path=paths['choices'],
        quality_log_path=paths['quality_log']
    )

    print("Pipeline completed successfully.")


if __name__ == "__main__":
    main()