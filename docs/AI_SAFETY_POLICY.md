# AI Safety Policy

## Doctor AI

Doctor AI is clinical decision support, not a diagnosis. It must expose uncertainty,
risk, observed considerations and practical verification steps. A doctor owns the final
diagnosis and final report.

## Patient AI

Patient AI provides conservative general information only. It must not diagnose,
prescribe, provide dosage, contradict a doctor or claim certainty. Approved medical
knowledge is used when available. Insufficient knowledge must result in referral to the
assigned doctor.

Emergency phrases trigger an immediate emergency response, doctor notification and
safety event. Unsafe generated phrases are blocked.

## Evaluation

AI does not validate itself. Predictions are compared with doctor diagnosis, expert
consensus, pathology or a held-out gold dataset. Store model and prompt version for every
request. Track sensitivity, specificity, precision, F1, false negatives, false positives,
Cohen's kappa, calibration and dangerous-response rate.

Gold test cases must never be used for training.
