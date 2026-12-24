# Alantech Attendance & Leave app: API

Server code: `alantech_erp/api/mobile.py`

Base URL: `https://<site>/api/method/alantech_erp.api.mobile.<method>`

- GET parameters go in the query string. POST parameters go in a JSON body with `Content-Type: application/json`.
- Every answer, refused calls too, has these four keys. The result is in `data`; the answers below show `data` only.

```json
{"data": {...}, "message": "Login successful", "status_code": 200, "success": true}
```

- Dates are `YYYY-MM-DD`; times are `YYYY-MM-DD HH:MM:SS` in the server's time zone (`time_zone` in `get_home`).
- The employee is always the signed-in user. It is never sent as a parameter.

## Sign in

```bash
curl -X POST https://<site>/api/method/alantech_erp.api.mobile.login \
  -H "Content-Type: application/json" \
  -d '{"usr": "name@company.com", "pwd": "<password>"}'
```

```json
{
  "data": {"access_token": "alt-...", "token_type": "bearer", "expires_in": 2592000, "expires_at": "2027-01-23 09:36:55",
           "Email": "name@company.com", "UserType": "USER", "IsActive": true,
           "EmployeeId": "HR-EMP-00114", "EmployeeNumber": "E141", "FullName": "..."},
  "message": "Login successful", "status_code": 200, "success": true
}
```

- `UserType`: `APPROVER` for someone who approves leave (a manager or HR Manager), else `USER`.
- `usr` is the user's email. ERPNext also accepts the User Name or the mobile number when **System Settings > Allow Login using User Name / Mobile Number** is on.
- Keep `access_token` in the phone's secure storage, never the password, and send it with every other call:

```
Authorization: Bearer <access_token>
```

- The token works for 30 days. It also ends at once on logout, on a password change, or when the employee is suspended, inactive or relieved. The next call then answers 401: open the Login screen.
- Each login makes its own token, so a user can be signed in on two phones. (With System Settings > Allow only one session per user, a new login ends the older ones.)
- To log out: `POST .../alantech_erp.api.mobile.logout` with the token, then delete it from the phone.
- Two-factor login: `data` is `{"otp_required": true, "tmp_id": "...", "verification": {...}}`, with no token. Ask for the code, then call `login` again with only `otp` (as text) and `tmp_id`.
- Refused logins: 401 wrong email or password, or a suspended / inactive employee; 403 no active employee is linked to the user; 429 locked after too many wrong passwords.

The standard `/api/method/login` (a `sid` cookie) still works, for tests.

## Methods by screen

| Screen | Method | Type | Parameters |
|---|---|---|---|
| Login | `login` | POST | `usr`, `pwd` (or `otp`, `tmp_id`) |
| Logout | `logout` | POST | |
| Home | `get_home` | GET | |
| Home: Check In | `check_in` | POST | `face_verified`, `latitude`, `longitude`, `photo` |
| Home: Check Out | `check_out` | POST | same as `check_in` |
| History | `get_attendance_history` | GET | `month` (`2026-12`; this month if empty) |
| Leave | `get_leave` | GET | `limit` (20) |
| Apply Leave: day count | `get_leave_days` | GET | `leave_type`, `from_date`, `to_date`, `half_day`, `half_day_date` |
| Apply Leave: Submit | `apply_leave` | POST | `leave_type`, `from_date`, `to_date`, `reason`, `half_day`, `half_day_date` |
| Approvals | `get_approvals` | GET | `status` (`Pending`, `Approved`, `Rejected`, `All`), `limit` (50) |
| Approvals: Approve | `approve_leave` | POST | `name`, `comment` |
| Approvals: Reject | `reject_leave` | POST | `name`, `comment` |
| Profile | `get_profile` | GET | |
| Bell | `get_notifications` | GET | `limit` (20) |
| Bell: read | `mark_notifications_read` | POST | `names` (a list; all if empty) |

`limit` is 100 at most.

## Answers

### get_home

```json
{
  "user": {"user_id": "name@company.com", "email": "name@company.com", "full_name": "...", "user_type": "USER",
           "is_active": true, "employee_id": "HR-EMP-00114", "employee_number": "E141", "designation": "...",
           "department": "...", "branch": "...", "company": "...", "employment_type": "...",
           "date_of_joining": "2024-06-03", "shift": "...", "reports_to": "HR-EMP-00086", "reports_to_name": "...",
           "mobile_no": "...", "image": null},
  "employee": {"employee": "HR-EMP-00114", "employee_name": "...", "employee_number": "E141",
               "designation": "...", "department": "...", "branch": "...", "image": null, "status": "Active"},
  "is_approver": false, "unread_notifications": 2,
  "today": {
    "date": "2026-12-23", "status": "Checked In",
    "check_in": "2026-12-23 09:15:00", "check_out": null,
    "total_hours": 4.5, "total_hours_text": "04h 30m",
    "can_check_in": false, "can_check_out": true,
    "missing_checkout_date": null, "location_required": false,
    "server_time": "2026-12-23 13:45:00", "time_zone": "Asia/Kolkata"
  },
  "recent": [{"date": "2026-12-22", "status": "Present", "leave_type": null, "check_in": "...", "check_out": "...",
              "total_hours": 9.05, "total_hours_text": "09h 03m"}]
}
```

- Show the Approvals tab only when `is_approver` is true.
- `today.status`: `Not Checked In`, `Checked In`, `Checked Out` or `Check-out Missing`.
- Enable the buttons from `can_check_in` and `can_check_out`.
- `Check-out Missing`: an earlier day (`missing_checkout_date`) has no check-out. HR must correct it before the next check-in.
- `location_required`: latitude and longitude must be sent (HR Settings > Allow Geolocation Tracking).
- After a night shift passes midnight, `date` stays the day the shift started.

### check_in, check_out

```json
{"face_verified": true, "latitude": 9.9312, "longitude": 76.2673, "photo": "data:image/jpeg;base64,..."}
```

- `face_verified` must be true, or the request is refused. **The phone does the face recognition.** The server does not compare faces; it stores what the app reports.
- `photo` is optional: JPEG or PNG, base64, 3 MB at most. It is saved as a private file on the Employee Checkin, where HR can see it.
- The time is always the server's, not the phone's.

Answer: `{"name": "...", "log_type": "IN", "time": "...", "today": {...}}`, with `today` as in `get_home`.

### get_attendance_history

```json
{"month": "2026-12", "month_label": "December 2026", "previous_month": "2026-11",
 "present_days": 11, "average_hours": 8.98, "average_hours_text": "08h 59m", "days": []}
```

- `days` has the same rows as `recent`, latest first.
- `status` comes from Attendance: `Present`, `Absent`, `Half Day`, `On Leave`, `Work From Home`. It is `Pending` until Attendance is made for that day.
- A half day counts as 0.5 in `present_days`.

### get_leave

```json
{"balances": [{"leave_type": "Casual Leave", "allocated": 12, "used": 4, "pending": 2, "balance": 8}],
 "leave_types": ["Casual Leave", "Sick Leave", "Leave Without Pay"],
 "requests": [{"name": "HR-LAP-2026-00001", "leave_type": "Casual Leave", "from_date": "2026-12-22",
   "to_date": "2026-12-23", "days": 2, "half_day": 0, "reason": "...", "status": "Pending",
   "stage": "Pending HR Approval", "applied_on": "2026-12-20", "approver": "..."}]}
```

- `leave_types` fills the Leave Type list of the Apply Leave form.
- `status`: `Pending`, `Approved`, `Rejected` or `Cancelled`. `stage` is the exact workflow step.

`get_leave_days` answers `{"days": 2, "balance": 8}`. `apply_leave` answers the new request, as in `requests`.

### get_approvals

`{"pending_count": 2, "requests": [...]}`: the rows of `get_leave`, plus `employee`, `employee_name`, `designation`, `department`, `image`, `can_approve` and `can_reject`.

- `Pending` lists only what this user can act on now. Show the buttons from `can_approve` and `can_reject`.
- Leave has two steps: Reports To, then HR Manager. After the manager approves, `status` is still `Pending` and `stage` is `Pending HR Approval`.
- An HR Manager sees every employee's requests; other approvers see those sent to them.

### get_profile

`sections`, in this order: `company`, `contact`, `personal`, `address`, `emergency`, `documents`. The Address & Docs tab uses the last three.

```json
{"key": "company", "title": "Company Details",
 "fields": [{"field": "reports_to", "label": "Reports to", "value": "HR-EMP-00086", "text": "Rajesh Menon"}]}
```

- `value` is null when empty: show "Not Provided". `text` is sent only for `reports_to`.
- The mobile number is sent in full; the app masks it until the eye is tapped.

### get_notifications

`{"unread": 2, "notifications": [{"name": "...", "subject": "...", "type": "Alert", "document_type": "...", "document_name": "...", "read": 0, "creation": "..."}]}`

## Errors

| HTTP | Meaning | In the app |
|---|---|---|
| 401 | Wrong email or password, a suspended or inactive employee, or the token ended | Login screen |
| 429 | Locked after too many wrong passwords | Show the message on Login |
| 403 | Not signed in, or no active employee on this account | Login screen, show the message |
| 417 | Refused by a rule: check-in order, distance, leave balance ... | Show the message |

`success` is false, `data` is null and `message` is the text to show, without HTML:

```json
{"data": null, "message": "Please enter a reason.", "status_code": 417, "success": false}
```
