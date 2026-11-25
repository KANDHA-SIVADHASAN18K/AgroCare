# AgroCare frontend

The app is served by the Flask backend from the repository root.

- `index.html` contains the shared shell and navigation.
- `src/main.js` serves the homepage and public page routes, dashboard/history views, validated image upload and result rendering, database-backed crop autocomplete, language selection, and API calls.
- `src/styles/global.css` contains responsive layouts and component styling.
- `src/data/diseases.js` retains legacy crop imagery, while `src/data/diseaseImages.js` maps verified Wikimedia Commons disease images with visible source/license links; the displayed crop and disease catalogues are loaded from Flask so the browser does not advertise crops absent from the backend.
- Direct routes include `/`, `/about`, `/services`, `/detect`, `/pest-detection`, `/weather`, `/crop-guidance`, `/history`, `/contact`, `/login`, `/register`, and `/dashboard`. Account routes explain that authentication is not implemented.
- Crop suggestions use `/api/crops`; selecting a crop loads its linked disease guides before image analysis. Image requests use multipart `FormData` with the `image` field.
- Wheat is not present in the backend crop catalogue and is therefore neither offered nor accepted for image analysis. No trained image model or training dataset is committed. Photo preview and symptom guidance remain available, but the analysis button stays disabled until the API reports a ready model.

Open the application through `http://127.0.0.1:5000`; do not open this file directly when testing API features.
