# Database ER diagram

Task: MED-23. Generated from `backend/app/models.py` with `python -m scripts.er_diagram`. Do not edit by hand.

```mermaid
erDiagram
    users |o--o{ audit_events : "user_id"
    clinics ||--o{ doctors : "clinic_id"
    users ||--o| doctors : "user_id"
    drugs ||--o{ dose_limits : "drug_id"
    drugs ||--o{ drug_names : "drug_id"
    drugs ||--o{ label_chunks : "drug_id"
    clinics |o--o{ patients : "clinic_id"
    users |o--o| patients : "user_id"
    drugs |o--o{ rules : "drug_id"
    drugs |o--o{ rules : "other_drug_id"
    doctors ||--o{ schedules : "doctor_id"
    patients ||--o{ schedules : "patient_id"
    doctors ||--o{ slots : "doctor_id"
    patients ||--o{ appointments : "patient_id"
    slots ||--o{ appointments : "slot_id"
    appointments |o--o{ visits : "appointment_id"
    doctors ||--o{ visits : "doctor_id"
    patients ||--o{ visits : "patient_id"
    appointments |o--o{ history_entries : "appointment_id"
    doctors |o--o{ history_entries : "confirmed_by"
    drugs |o--o{ history_entries : "drug_id"
    patients ||--o{ history_entries : "patient_id"
    history_entries |o--o{ history_entries : "replaces_id"
    visits |o--o{ history_entries : "visit_id"
    doctors ||--o{ prescriptions : "doctor_id"
    drugs ||--o{ prescriptions : "drug_id"
    patients ||--o{ prescriptions : "patient_id"
    visits |o--o{ prescriptions : "visit_id"
    doctors ||--o{ visit_versions : "doctor_id"
    visits ||--o{ visit_versions : "visit_id"
    prescriptions ||--o{ alerts : "prescription_id"
    rules |o--o{ alerts : "rule_id"
    prescriptions ||--o{ schedule_items : "prescription_id"
    schedules ||--o{ schedule_items : "schedule_id"
    alerts ||--o{ decisions : "alert_id"
    doctors ||--o{ decisions : "doctor_id"
    clinics {
        integer id PK
        string name UK
        string city
    }
    drugs {
        integer id PK
        string ingredient UK
        string drug_class
        string rxcui
    }
    users {
        integer id PK
        string login UK
        string password_hash
        enum role
        boolean is_active
        integer failed_attempts
        datetime locked_until
        integer token_version
        datetime created_at
    }
    audit_events {
        integer id PK
        datetime occurred_at
        integer user_id FK
        enum role
        string action
        string object_type
        integer object_id
        boolean success
    }
    doctors {
        integer id PK
        integer user_id FK, UK
        integer clinic_id FK
        string full_name
        string specialty
    }
    dose_limits {
        integer id PK
        integer drug_id FK
        integer min_age_years
        integer max_age_years
        double max_single_mg
        double max_daily_mg
        string source
        string source_version
        date source_date
    }
    drug_names {
        integer id PK
        integer drug_id FK
        string name UK
        boolean is_brand
    }
    label_chunks {
        integer id PK
        integer drug_id FK
        string section
        text content
        string source
        string source_version
        date source_date
        vector embedding
    }
    patients {
        integer id PK
        integer user_id FK, UK
        integer clinic_id FK
        string full_name
        date birth_date
        string sex
        string phone
    }
    rules {
        integer id PK
        string code UK
        enum kind
        enum severity
        integer drug_id FK
        integer other_drug_id FK
        string drug_class
        string other_drug_class
        string condition_code
        text mechanism
        text recommendation
        string source
        string source_version
        date source_date
        boolean active
    }
    schedules {
        integer id PK
        integer patient_id FK
        integer doctor_id FK
        date start_date
        enum status
        datetime created_at
        datetime approved_at
    }
    slots {
        integer id PK
        integer doctor_id FK
        datetime starts_at
        datetime ends_at
        datetime removed_at
    }
    appointments {
        integer id PK
        integer slot_id FK
        integer patient_id FK
        enum status
        datetime created_at
    }
    visits {
        integer id PK
        integer patient_id FK
        integer doctor_id FK
        integer appointment_id FK
        text note
        datetime created_at
    }
    history_entries {
        integer id PK
        integer patient_id FK
        enum kind
        string code
        integer drug_id FK
        string title
        text details
        enum source
        enum status
        integer confirmed_by FK
        integer visit_id FK
        integer appointment_id FK
        integer replaces_id FK
        datetime recorded_at
    }
    prescriptions {
        integer id PK
        integer patient_id FK
        integer doctor_id FK
        integer visit_id FK
        integer drug_id FK
        double dose_mg
        integer times_per_day
        integer duration_days
        string intake_condition
        string check_summary
        string dose_status
        json check_gaps
        datetime created_at
    }
    visit_versions {
        integer id PK
        integer visit_id FK
        integer version
        text note
        integer doctor_id FK
        datetime created_at
    }
    alerts {
        integer id PK
        integer prescription_id FK
        integer rule_id FK
        enum kind
        enum severity
        string patient_factor
        text message
        string rule_code
        string conflicting_item
        text mechanism
        text recommendation
        string source
        string source_version
        date source_date
        datetime created_at
    }
    schedule_items {
        integer id PK
        integer schedule_id FK
        integer prescription_id FK
        string meal
        json times
        date end_date
    }
    decisions {
        integer id PK
        integer alert_id FK
        integer doctor_id FK
        enum action
        text comment
        datetime created_at
    }
```
