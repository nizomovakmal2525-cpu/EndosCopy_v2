# Role Matrix

| Action | CEO | Clinic Admin | Doctor | Patient | Support |
|---|---:|---:|---:|---:|---:|
| Create/archive clinic | Yes | No | No | No | No |
| Create clinic admin | Yes | No | No | No | No |
| Create/suspend doctor | No | Own clinic | No | No | No |
| Create/reset patient | No | No | Assigned patients | No | No |
| Run image analysis | No | No | Assigned patients | No | No |
| Review/evaluate AI | No | No | Own analyses | No | No |
| Patient AI advice | No | No | No | Yes | No |
| Doctor-patient chat | No | No | Assigned patients | Assigned doctor | No |
| Publish news | Yes | No | No | No | No |
| View clinic audit | All clinics | Own clinic | No | No | No |
| Resolve support ticket | Oversight | Own clinic metadata | No | Own tickets | Yes |
| Configure integration | Yes | No | No | No | No |

Every non-CEO query must be clinic-scoped. Object ownership is checked in addition to role.
