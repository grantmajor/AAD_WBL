from qualtrics_pipeline import run_pipeline
from postgres_loader import ingest
import argparse


def main() -> None:
    parser = argparse.ArgumentParser(description='Run the Qualtrics pipeline and load PostgreSQL.')
    parser.add_argument('--survey-id', required=True)
    args = parser.parse_args()

    survey_id = args.survey_id
    paths = run_pipeline(survey_id)

    ingest(
        survey_id=survey_id,
        survey_name=paths.get('survey_name'),
        responses_path=paths['responses'],
        questions_path=paths['questions'],
        choices_path=paths['choices'],
        quality_log_path=paths['quality_log'],
    )

    print('Pipeline completed successfully.')


if __name__ == '__main__':
    main()