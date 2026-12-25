# Design note: Practice with Margaret

**Design choices.** A native audio model carries the conversation so tone and pace can shape Margaret's replies. A Python server holds the API key. A separate text model, backed by a phrase list and an "I need help" button, decides when to stop, so this does not rest on the character prompt. Refusal is treated as her right: feedback rewards consent and alternatives, not just getting her showered. No audio or transcript is saved by the app; both are sent to Google for processing.

**Limitations.** Distress detection can miss cases or trigger wrongly, reads words only (not tone), and acts after a short delay. A trainer should be available. Scores are unvalidated and can vary between runs. Transcription errors, especially with accents, affect feedback. Behaviour is prompt-driven, not guaranteed. English only tested [confirm]. Sessions are capped at 10 minutes. Free-tier data may be used by Google, so use invented details only.

**Cost per session.** Measured over [N] runs of [minutes] minutes: live voice $[from screen]; safety and feedback text tokens [from screen], priced at [current rate]. Live rates assumed per million tokens: audio $3 in, $12 out; text $0.75 in, $4.50 out. Hosting extra.

**Test results.** [What passed and what failed]

**Next steps.** Review Margaret and the scoring rubric with a care trainer; test with invented scripts across accents; alert a trainer automatically; more scenarios; consent notice and data policy before any real student use.
