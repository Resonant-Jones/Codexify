import React, { createContext, useContext, useState, useEffect, useRef } from "react";

import { openExternalUrl } from "@/lib/runtimeConfig";

import { requestWorkspaceOpen } from "../state/useWorkspaceState";
import {
  loadView,
  documentAccess,
  type DocumentAccess,
  loadAttachment,
  STRUCTURED_MIME,
  type Target,
  type DocumentView,
  type Run,
  type Block,
  type Attachment,
  type Cell,
} from "../structuredDocument";
import "./StructuredDocument.css";

const Navigate = createContext<(target: Target) => void>(() => {});
function Link({ target, children }: { target: Target | null; children?: React.ReactNode }) {
  const open = useContext(Navigate);
  if (!target) return <span className="sd-note">{children} (Unresolved reference)</span>;
  return (
    <button type="button" onClick={() => open(target)}>
      {children || target.title}
    </button>
  );
}
function External({ url, children }: { url: string; children: React.ReactNode }) {
  try {
    const parsed = new URL(url);
    if (["https:", "http:"].includes(parsed.protocol) && !parsed.username && !parsed.password)
      return (
        <button type="button" onClick={() => void openExternalUrl(parsed.href)}>
          {children} ↗
        </button>
      );
  } catch {
    /* Keep invalid links as literal text. */
  }
  return <>{children}</>;
}
function Runs({ items }: { items: Run[] }) {
  return (
    <>
      {items.map((r, i) => {
        let text: React.ReactNode = r.text ?? "Unavailable";
        if (r.marks.includes("bold")) text = <strong>{text}</strong>;
        if (r.marks.includes("italic")) text = <em>{text}</em>;
        if (r.marks.includes("underline")) text = <u>{text}</u>;
        if (r.marks.includes("strikethrough")) text = <s>{text}</s>;
        if (r.marks.includes("code")) text = <code>{text}</code>;
        return (
          <span className="sd-run" key={i}>
            {r.link ? (
              <Link target={r.target}>{text}</Link>
            ) : r.href ? (
              <External url={r.href}>{text}</External>
            ) : (
              text
            )}
          </span>
        );
      })}
    </>
  );
}

function FileView({ file }: { file: Attachment }) {
  const [image, setImage] = useState("");
  const [failed, setFailed] = useState(false);
  const verified = file.state === "verified";
  useEffect(() => {
    if (!verified || file.mime !== "image/png") return;
    const controller = new AbortController();
    let objectUrl: string | undefined;
    loadAttachment(file, controller.signal)
      .then((url) => {
        if (controller.signal.aborted) {
          URL.revokeObjectURL(url);
          return;
        }
        objectUrl = url;
        setImage(url);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [file, verified]);
  async function download() {
    try {
      const url = await loadAttachment(file);
      const a = document.createElement("a");
      a.href = url;
      const extension = file.mime === "image/png" ? ".png" : ".pdf";
      const name = file.name.replace(/[\\/\u202a-\u202e\u2066-\u2069]/g, "_");
      a.download = name.toLowerCase().endsWith(extension) ? name : name + extension;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setFailed(true);
    }
  }
  return (
    <figure>
      {image && <img src={image} alt={file.name} onError={() => setFailed(true)} />}
      <figcaption>
        {verified ? (
          <button type="button" onClick={download}>
            Download {file.name}
          </button>
        ) : (
          <>
            {file.name} ·{" "}
            <span className="sd-note">Unavailable ({file.state.replace(/_/g, " ")})</span>
          </>
        )}
        {failed && <span role="alert"> Attachment unavailable</span>}
        {file.caption.length > 0 && (
          <div className="sd-note">
            <Runs items={file.caption} />
          </div>
        )}
      </figcaption>
    </figure>
  );
}

function Blocks({ items }: { items: Block[] }) {
  const result: React.ReactNode[] = [];
  for (let i = 0; i < items.length; i++) {
    const b = items[i];
    if (b.kind === "bullet_item" || b.kind === "numbered_item") {
      const List = b.kind === "bullet_item" ? "ul" : "ol";
      const start = i;
      while (items[i + 1]?.kind === b.kind) i++;
      result.push(
        <List key={start}>
          {items.slice(start, i + 1).map((item, j) => (
            <li key={j}>
              <Runs items={item.runs} />
              <Blocks items={item.children} />
            </li>
          ))}
        </List>
      );
    } else result.push(<Content key={i} block={b} />);
  }
  return <>{result}</>;
}
function Content({ block: b }: { block: Block }) {
  const text = <Runs items={b.runs} />;
  const children = b.children.length ? (
    <div className="sd-nested">
      <Blocks items={b.children} />
    </div>
  ) : null;
  let main: React.ReactNode;
  switch (b.kind) {
    case "paragraph":
      main = <p>{text}</p>;
      break;
    case "heading":
      main = b.level === 1 ? <h2>{text}</h2> : b.level === 2 ? <h3>{text}</h3> : <h4>{text}</h4>;
      break;
    case "toggle":
      return (
        <details>
          <summary>{text}</summary>
          {children}
        </details>
      );
    case "check_item":
      main = (
        <label>
          {b.checked === null ? (
            "Status unavailable"
          ) : (
            <input type="checkbox" checked={b.checked} disabled />
          )}{" "}
          {text}
        </label>
      );
      break;
    case "callout":
      main = <aside>{text}</aside>;
      break;
    case "quote":
      main = <blockquote>{text}</blockquote>;
      break;
    case "divider":
      main = <hr />;
      break;
    case "code":
      main = (
        <pre>
          <code>{b.runs.map((r) => r.text).join("")}</code>
        </pre>
      );
      break;
    case "document_link":
    case "child_document":
      main = (
        <p>
          <Link target={b.target}>{b.label}</Link>
        </p>
      );
      break;
    case "image":
    case "file":
      main = b.asset ? <FileView file={b.asset} /> : "Attachment unavailable";
      break;
    case "inline_table":
      return b.children.length ? (
        <div className="sd-scroll" role="region" aria-label="Inline table" tabIndex={0}>
          <table>
            <tbody>
              {b.children.map((row, i) => (
                <tr key={i}>
                  {row.kind === "table_row" ? (
                    row.cells.map((cell, j) => {
                      const column = b.column_header && i === 0;
                      return column || (b.row_header && j === 0) ? (
                        <th key={j} scope={column ? "col" : "row"}>
                          <Runs items={cell} />
                        </th>
                      ) : (
                        <td key={j}>
                          <Runs items={cell} />
                        </td>
                      );
                    })
                  ) : (
                    <td>Unsupported row</td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>Table rows unavailable</p>
      );
    default:
      main = <p className="sd-note">Unsupported block · preserved without preview</p>;
  }
  return (
    <>
      {main}
      {children}
    </>
  );
}

function Value({ cell: c }: { cell: Cell }) {
  if (c.kind === "opaque") return <>Unsupported</>;
  if (c.kind === "unavailable") return <>Unavailable</>;
  if (c.files)
    return c.files.length ? (
      <>
        {c.files.map((f) => (
          <FileView file={f} key={f.key} />
        ))}
      </>
    ) : (
      <>Empty</>
    );
  if (c.links)
    return c.links.length ? (
      <>
        {c.links.map((ref, i) => (
          <div key={i}>
            <Link target={ref} />
          </div>
        ))}
      </>
    ) : (
      <>Empty</>
    );
  if (c.runs) return c.runs.some((run) => run.text !== "") ? <Runs items={c.runs} /> : <>Empty</>;
  if (c.value === null) return <>Null</>;
  if (c.value === "") return <>Empty</>;
  if (c.kind === "url" && typeof c.value === "string")
    return <External url={c.value}>{c.value}</External>;
  return <>{String(c.value)}</>;
}

function Tables({
  view,
  offset,
  move,
}: {
  view: DocumentView;
  offset: number;
  move: (offset: number) => void;
}) {
  const size = view.page_size;
  const total = Math.max(0, ...view.tables.map((t) => t.total ?? 0));
  return (
    <>
      {view.tables.map((table, i) => (
        <section key={i}>
          <div
            className="sd-scroll"
            role="region"
            tabIndex={0}
            aria-label={view.title + (table.total === 1 ? " record" : " records")}
          >
            <table>
              <caption>
                {table.total === null
                  ? "Record membership unavailable"
                  : table.total + (table.total === 1 ? " record" : " records")}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Record page</th>
                  {table.columns.map((p, j) => (
                    <th key={j} scope="col">
                      {p.name}
                      <small>{p.kind.replace(/_/g, " ")}</small>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {table.records.map((row, j) => (
                  <tr key={j}>
                    <th scope="row">
                      <Link target={row.page} />
                    </th>
                    {row.page ? (
                      row.cells.map((c, k) => (
                        <td key={k}>
                          <Value cell={c} />
                        </td>
                      ))
                    ) : (
                      <td colSpan={table.columns.length}>Unavailable</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
      {total > size && (
        <nav aria-label="Records">
          <button disabled={!offset} onClick={() => move(offset - size)}>
            Previous
          </button>{" "}
          {offset + 1}–{Math.min(offset + size, total)} of {total}{" "}
          <button disabled={offset + size >= total} onClick={() => move(offset + size)}>
            Next
          </button>
        </nav>
      )}
    </>
  );
}

function openDocument(target: Target) {
  requestWorkspaceOpen({
    doc: {
      id: target.id,
      title: target.title,
      name: target.title,
      ext: "doc",
      type: "file",
      artifactType: "uploaded",
      mime_type: STRUCTURED_MIME,
    },
    source: "documents",
    targetView: "documents",
  });
}
function GuardianAccess({ id }: { id: string }) {
  const [state, setState] = useState<DocumentAccess>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const current = useRef<AbortController | undefined>(undefined);
  const update = React.useCallback(
    async (selection?: Pick<DocumentAccess, "project_id" | "enabled">) => {
      current.current?.abort();
      const controller = new AbortController();
      current.current = controller;
      setBusy(Boolean(selection));
      setFailed(false);
      try {
        const next = await documentAccess(id, controller.signal, selection);
        if (!controller.signal.aborted) setState(next);
      } catch {
        if (!controller.signal.aborted) {
          setState(undefined);
          setFailed(true);
        }
      } finally {
        if (!controller.signal.aborted) setBusy(false);
      }
    },
    [id]
  );
  useEffect(() => {
    void update();
    return () => current.current?.abort();
  }, [update, refresh]);
  const waiting = state?.enabled && ["pending", "processing"].includes(state.embedding_status);
  useEffect(() => {
    if (!waiting || busy) return;
    const timer = setTimeout(() => setRefresh((n) => n + 1), 3000);
    return () => clearTimeout(timer);
  }, [waiting, busy, state]);
  if (!state)
    return failed ? (
      <p role="alert">
        Could not confirm Guardian access.{" "}
        <button onClick={() => setRefresh((n) => n + 1)}>Check again</button>
      </p>
    ) : (
      <p role="status">Checking Guardian access…</p>
    );
  const change = (enabled: boolean) => void update({ enabled, project_id: state.project_id });
  const status = {
    pending: "Indexing pending",
    processing: "Indexing in progress",
    ready: "Index ready",
    failed: "Indexing failed",
  };
  return (
    <aside aria-label="Guardian access">
      <label>
        <input
          type="checkbox"
          checked={state.enabled}
          disabled={busy}
          onChange={(e) => change(e.currentTarget.checked)}
        />{" "}
        Available to Guardian in <strong>{state.project_name}</strong>
      </label>
      <div role="status">
        {busy
          ? "Saving…"
          : !state.enabled
            ? "Reading only. Guardian cannot recall this document."
            : status[state.embedding_status]}
      </div>
      <small>Applies only to this document. You can still read it when access is off.</small>
      {state.enabled && ["pending", "failed"].includes(state.embedding_status) && (
        <div>
          <button disabled={busy} onClick={() => change(true)}>
            Retry indexing
          </button>
        </div>
      )}
    </aside>
  );
}

export default function StructuredDocument({ id }: { id: string }) {
  // Keep orientation only for links followed in this Inspector. A fresh
  // Shelf selection starts a new trail and always loads from Guardian.
  const [navigation, setNavigation] = useState<{ id: string; parents: Target[] }>({
    id,
    parents: [],
  });
  const trail = navigation.id === id ? navigation.parents : [];
  const [page, setPage] = useState({ id, offset: 0 });
  const offset = page.id === id ? page.offset : 0;
  const [result, setResult] = useState<{ id: string; offset: number; view: DocumentView | null }>();
  const heading = useRef<HTMLHeadingElement>(null);
  const active = result?.id === id && result.offset === offset ? result : undefined;
  const view = active?.view;
  useEffect(() => {
    const controller = new AbortController();
    loadView(id, offset, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setResult({ id, offset, view: data });
      })
      .catch(() => {
        if (!controller.signal.aborted) setResult({ id, offset, view: null });
      });
    return () => controller.abort();
  }, [id, offset]);
  useEffect(() => {
    if (view) heading.current?.focus();
  }, [view]);
  const previous = trail[trail.length - 1];
  const back = previous && (
    <button
      type="button"
      onClick={() => {
        setNavigation({ id: previous.id, parents: trail.slice(0, -1) });
        openDocument(previous);
      }}
    >
      ← Back to {previous.title}
    </button>
  );
  if (!active) return <p role="status">Loading document…</p>;
  if (!view)
    return (
      <div>
        {back}
        <p role="alert">Document unavailable</p>
      </div>
    );
  function navigate(target: Target) {
    if (!view || target.id === view.id) return;
    setNavigation({
      id: target.id,
      parents: [...trail.slice(-24), { id: view.id, title: view.title }],
    });
    setPage({ id: target.id, offset: 0 });
    openDocument(target);
  }
  return (
    <Navigate.Provider value={navigate}>
      <article className="structured-document" key={id + ":" + offset}>
        {back}
        <h1 ref={heading} tabIndex={-1}>
          {view.title}
        </h1>
        {view.accessControl && <GuardianAccess key={id} id={id} />}
        <details className="sd-note">
          <summary>
            Imported from {view.provider.charAt(0).toUpperCase() + view.provider.slice(1)}
            {!view.complete ? " · Partial capture" : ""}
          </summary>
          <p>
            Captured {view.captured}. {view.preserved} preserved fields, {view.unsupported}{" "}
            unsupported and {view.unavailable} unavailable. Calculations show captured results only.
          </p>
        </details>
        {view.blocks ? (
          <Blocks items={view.blocks} />
        ) : (
          view.kind === "page" && <p>Page content unavailable</p>
        )}
        {view.kind === "database" && !view.tables.length && <p>Schema unavailable</p>}
        <Tables view={view} offset={offset} move={(next) => setPage({ id, offset: next })} />
      </article>
    </Navigate.Provider>
  );
}
