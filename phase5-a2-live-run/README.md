Task 7 setup reproduced with troubleshooting. Compare the test fixture with the requirements before running local validation.

## Library Reservations: community event room capacity

For an event booking, compare the requested attendee count with the maximum capacity of the selected room. The capacity is a room-specific value from the booking fixture or the authoritative room record. The approved change specifies no universal room limit. A count equal to the room capacity is within the limit. A count above it is outside the limit and should be rejected when the service-side rule is implemented or verified. Passing this single check says nothing about room availability or other booking rules.

### Reproduce the documented setup and boundary checks

1. Extract the foundation ZIP into a clean local directory. From that directory run `Get-ChildItem -File` and `Get-Content .\README.md`. The accepted synthetic foundation ZIP contains only this documentation. There is no FastAPI app, PostgreSQL schema, or runnable fixture in the archive. Use the project setup checklist and accepted dependencies to locate those components if they are available separately.
2. For a local check that requires only Python 3, run the following PowerShell snippet from that directory. It creates an in-memory example with a capacity of 10 and checks requests for 9, 10, and 11 attendees. The example capacity is synthetic. The check is a reference for the intended rule and does not invoke a booking API or database.

```powershell
@"
room_capacity = 10
for attendees, expected in ((9, True), (10, True), (11, False)):
    within_capacity = attendees <= room_capacity
    assert within_capacity == expected, (attendees, within_capacity)
    print(f"{attendees} attendees: within capacity = {within_capacity}")
"@ | python -
```

Expected output is True, True, then False. When a runnable implementation is available, repeat these cases using the same room identifier and check the actual booking result. This ZIP contains no evidence of a runtime capacity check or test execution against the service.

### Troubleshooting

- If Python is unavailable on the shell path, run `python --version` and use the existing Python 3 environment documented by the project checklist. Keep the synthetic attendee counts unchanged.
- If the exact-capacity case fails, confirm the room identifier and capacity came from the same fixture record and check whether the comparison treats an equal count as within capacity. If an over-capacity case passes, inspect which room capacity and attendee count reached validation before changing any thresholds.
- If the capacity is blank or the room identifier cannot be matched, correct the authoritative room fixture or report that setup blocker. Do not guess a room limit or treat missing data as proof the booking meets it.