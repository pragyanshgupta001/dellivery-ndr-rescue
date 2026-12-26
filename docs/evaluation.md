# Dellivery NDR Rescue — Evaluation

## Dataset

The pilot dataset contains 300 customer conversations
in English, Hindi, Hinglish and Tamil.

Each conversation contains customer turns and a gold
expected outcome.

The raw dataset is excluded from the public repository
to protect customer information.

## Evaluation Modes

### Offline Mode

Evaluates deterministic rules, language detection,
conversation state management, structured action
generation and conservative fallback behavior.

No LLM provider requests or live TMS writes are made.

### Live Mode

Uses the production LangGraph classification pipeline,
including Gnani and Groq where required.

Live TMS writes remain disabled.

## Metrics

- Structured outcome accuracy
- Accuracy by language
- Accuracy by expected action
- Date and delivery slot correctness
- Address and pincode correctness
- Premature action detection
- Policy-routing correctness
- Average evaluation latency
- Correct recovery actions
- LLM provider cost per recovery action

## Reproducibility

The evaluation uses a fixed simulated reference date
of 2026-12-28.

This prevents weekday-dependent variations in relative
delivery-date evaluation.

## Limitations

- Evaluation measures confirmed structured actions,
  not actual successful deliveries.
- Pincode serviceability is simulated.
- No-reply cases require background worker evaluation.
- Policy-routing checks do not establish full
  semantic or linguistic response quality.
- Offline mode does not measure live LLM performance.
- The supplied dataset is a development benchmark,
  not an independent hidden test set.

## Commands

Run from the backend directory:

python -m evaluation.runner --mode offline

python -m evaluation.runner --mode live --limit 10

## Results

Results will be added after executing the evaluation.