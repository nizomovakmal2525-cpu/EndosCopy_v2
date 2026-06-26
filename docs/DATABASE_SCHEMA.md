# Database Schema

Core groups:

- Identity: `users`, `sessions`, `consents`
- Tenant/accounting: `clinics`, `subscription_plans`, `clinic_subscriptions`
- Clinical workflow: `doctor_profiles`, `doctor_patients`, `images`, `analyses`, `analysis_reviews`
- Care workflow: `appointments`, `treatment_plans`, `chat_conversations`, `chat_messages`
- Patient AI and support: `patient_ai_chats`, `support_tickets`, `news_articles`
- Audit and AI logs: `audit_logs`, `ai_requests`, `ai_prompts`, `ai_models`
- AI quality: `ai_evaluations`, `ai_safety_events`, `gold_dataset_cases`, `medical_knowledge_base`
- Generated output: `generated_documents`
- Integration: `clinic_integrations`, `clinic_api_keys`, `external_mappings`, `webhook_events`, `integration_logs`
- Security monitoring: `login_attempts`, `security_alerts`, `login_devices`

Security notes:

- Passwords use Argon2 through `pwdlib`.
- Session and API tokens are stored as hashes.
- Chat, support and patient AI text are encrypted at rest.
- Audit logs are hash-chained.
- Production migrations run with `endoscan_migrator`; runtime uses `endoscan_app`.
