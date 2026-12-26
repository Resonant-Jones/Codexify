import { createRoot } from "react-dom/client";
import { Lab } from "./Lab";
import { Reference } from "./Specimen";
import "./lab.css";

const params = new URLSearchParams(window.location.search);
createRoot(document.getElementById("root")!).render(
  params.has("reference") ? <Reference params={params} /> : <Lab />
);
