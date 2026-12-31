import { createRoot } from "react-dom/client";
import { Lab } from "./Lab";
import { Reference, type ReferenceView } from "./Reference";
import "./lab.css";

const root = createRoot(document.getElementById("root")!);
if (new URLSearchParams(window.location.search).has("reference")) {
  window.addEventListener("pagehide", event => {
    if (!event.persisted) root.unmount();
  });
  document.addEventListener("km-reference", event => {
    root.render(<Reference {...(event as CustomEvent<ReferenceView>).detail} />);
  });
} else {
  root.render(<Lab />);
}
