# API reference

Base path: `/api`. Interactive OpenAPI docs: `/api/docs` (Swagger) and `/api/openapi.json`.

Authentication: `POST /api/auth/login` sets an httpOnly `edvance_session` cookie. A `Authorization: Bearer <token>` header is also accepted. Errors use one shape:

```json
{"error": {"code": "not_found", "message": "Application not found", "details": {}}}
```

Validation errors return 422 with `details.fields`. Access to another user's application returns 404 rather than 403 so IDs cannot be probed.

## Endpoints

### auth

| Method | Path | Summary |
|---|---|---|
| POST | `/api/auth/register` | Register |
| POST | `/api/auth/login` | Login |
| POST | `/api/auth/logout` | Logout |
| GET | `/api/auth/me` | Me |
| POST | `/api/auth/change-password` | Change Password |
| POST | `/api/auth/forgot-password` | Forgot Password (always 202; emails a link to active students) |
| POST | `/api/auth/reset-password` | Reset Password (`token` from the emailed link, `new_password`) |

### students

| Method | Path | Summary |
|---|---|---|
| GET | `/api/students/me` | Get Profile |
| PUT | `/api/students/me` | Update Profile |
| GET | `/api/catalog/loan-products` | Catalog Products |
| GET | `/api/catalog/institutions` | Catalog Institutions |
| GET | `/api/catalog/document-types` | Catalog Document Types |
| GET | `/api/catalog/requirements` | Catalog Requirements |

### applications

| Method | Path | Summary |
|---|---|---|
| POST | `/api/applications` | Create Application |
| GET | `/api/applications` | List Applications |
| GET | `/api/applications/{application_id}` | Get Application |
| PATCH | `/api/applications/{application_id}` | Update Application |
| POST | `/api/applications/{application_id}/submit` | Submit Application |
| POST | `/api/applications/{application_id}/withdraw` | Withdraw Application |
| GET | `/api/applications/{application_id}/history` | Application History |

### documents

| Method | Path | Summary |
|---|---|---|
| POST | `/api/applications/{application_id}/documents` | Upload Document |
| GET | `/api/applications/{application_id}/documents` | List Documents |
| GET | `/api/documents/{document_id}` | Get Document |
| DELETE | `/api/documents/{document_id}` | Delete Document |
| GET | `/api/documents/{document_id}/preview` | Preview Document |
| GET | `/api/documents/{document_id}/versions/{version_no}/preview` | Preview Version |
| POST | `/api/documents/{document_id}/replace` | Replace Document |
| POST | `/api/documents/{document_id}/reprocess` | Reprocess Document |

### quality-check

| Method | Path | Summary |
|---|---|---|
| POST | `/api/applications/{application_id}/qc/start` | Start Qc |
| GET | `/api/applications/{application_id}/qc/status` | Qc Status |
| GET | `/api/applications/{application_id}/qc/report` | Qc Report |
| GET | `/api/applications/{application_id}/qc/reports` | Qc Report History |
| GET | `/api/qc/reports/{report_id}` | Qc Report By Id |
| GET | `/api/applications/{application_id}/qc/discrepancies` | Qc Discrepancies |
| POST | `/api/qc/results/{result_id}/resolve` | Resolve Result |
| POST | `/api/qc/flags/{flag_id}/review` | Review Flag |
| POST | `/api/applications/{application_id}/qc/complete-review` | Complete Review |

### loan-managers

| Method | Path | Summary |
|---|---|---|
| POST | `/api/applications/{application_id}/assign` | Assign Application |
| POST | `/api/documents/{document_id}/fields/{field_id}/confirm` | Confirm Field |
| POST | `/api/documents/{document_id}/fields/{field_id}/correct` | Correct Field |
| POST | `/api/documents/{document_id}/fields` | Add Field |
| POST | `/api/documents/{document_id}/verify` | Verify Document |
| POST | `/api/documents/{document_id}/request-replacement` | Request Replacement |
| GET | `/api/documents/{document_id}/verification-history` | Verification History |
| POST | `/api/applications/{application_id}/request-documents` | Request Documents |
| POST | `/api/applications/{application_id}/decision` | Record Decision |
| GET | `/api/applications/{application_id}/decision` | Get Decision |
| GET | `/api/applications/{application_id}/repayment-plan` | Get Repayment Plan |
| POST | `/api/applications/{application_id}/disbursements` | Schedule Disbursement |
| POST | `/api/applications/{application_id}/disbursements/{disbursement_id}/mark-paid` | Mark Disbursement Paid |
| POST | `/api/applications/{application_id}/disbursements/{disbursement_id}/cancel` | Cancel Disbursement |
| GET | `/api/managers/me/overview` | Manager Overview |

### eligibility

| Method | Path | Summary |
|---|---|---|
| POST | `/api/applications/{application_id}/eligibility/run` | Run Assessment |
| GET | `/api/applications/{application_id}/eligibility` | Get Assessment |
| GET | `/api/eligibility/metrics` | List Metrics |

### admin

| Method | Path | Summary |
|---|---|---|
| GET | `/api/admin/users` | List Users |
| POST | `/api/admin/users` | Create User |
| PATCH | `/api/admin/users/{user_id}` | Update User |
| GET | `/api/admin/managers` | List Managers |
| PATCH | `/api/admin/managers/{manager_id}` | Update Manager |
| GET | `/api/admin/assignments` | List Assignments |
| GET | `/api/admin/loan-products` | List Products |
| POST | `/api/admin/loan-products` | Create Product |
| PUT | `/api/admin/loan-products/{product_id}` | Update Product |
| GET | `/api/admin/requirements` | List Requirements |
| POST | `/api/admin/requirements` | Create Requirement |
| PUT | `/api/admin/requirements/{req_id}` | Update Requirement |
| DELETE | `/api/admin/requirements/{req_id}` | Deactivate Requirement |
| GET | `/api/admin/rules` | List Rules |
| POST | `/api/admin/rules` | Create Rule |
| PUT | `/api/admin/rules/{rule_id}` | Update Rule |
| POST | `/api/admin/institutions` | Create Institution |
| PUT | `/api/admin/institutions/{inst_id}` | Update Institution |
| POST | `/api/admin/institutions/{inst_id}/courses` | Create Course |
| GET | `/api/admin/audit-logs` | Audit Logs |
| GET | `/api/admin/system/health` | System Health |

### analytics

| Method | Path | Summary |
|---|---|---|
| GET | `/api/analytics/overview` | Overview |
| GET | `/api/analytics/status-timeline` | Status Timeline |

### notifications

| Method | Path | Summary |
|---|---|---|
| GET | `/api/notifications` | List Notifications |
| POST | `/api/notifications/{notification_id}/read` | Mark Read |
| POST | `/api/notifications/read-all` | Mark All Read |

### system

| Method | Path | Summary |
|---|---|---|
| GET | `/api/health` | Health |
