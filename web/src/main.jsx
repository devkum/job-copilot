// Where the screens start: put <App /> into the empty page from index.html.
import { createRoot } from "react-dom/client";
import "@fontsource-variable/figtree";
import "./style.css";
import App from "./App.jsx";

createRoot(document.getElementById("app")).render(<App />);
