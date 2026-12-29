# Campus Equipment Lending and Reservation Platform

Offline synthetic internship fixture. Students use the catalogue and reserve
equipment, while the lending desk alone changes checkout and return status.
The application is a local exercise. The borrower field represents fixture
identifiers and does not implement production identity verification.

Install from this fixture folder with npm. Set MONGO_URL for a disposable MongoDB
database and DEMO_DESK_KEY to a private local value. Populate the equipments
collection with equipmentId, label, maintenance and an empty bookings array.
Run npm run api and npm run web in separate terminals. The React dev server
proxies API requests to the local Express application.

Use npm test to check the interval comparison. Test source travels with
the relevant stage's ZIP. A passing unit check does not establish MongoDB
execution, concurrent database isolation or real human collaboration.
The Python rehearsal uses offline model fixtures and validated application APIs.
