import { useEffect, useId, useRef, type ReactNode } from "react";

/**
 * A modal dialog on the native element: the browser keeps the focus inside, closes it on Escape and
 * gives the focus back. A click on the backdrop closes it too.
 */
export function Dialog({ title, onClose, children, className = "", hideTitle = false }: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  className?: string;
  hideTitle?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", ""); // jsdom
    return () => dialog.close?.();
  }, []);
  return (
    <dialog
      ref={ref}
      className={`dialog ${className}`.trim()}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onKeyDown={(event) => event.key === "Escape" && (event.preventDefault(), onClose())}
      onClick={(event) => event.target === ref.current && onClose()}
    >
      <div className="dialog__body">
        <header className={hideTitle ? "sr-only" : "dialog__header"}>
          <h2 id={titleId}>{title}</h2>
          {!hideTitle && (
            <button type="button" className="button--quiet" onClick={onClose}>
              Close
            </button>
          )}
        </header>
        {children}
      </div>
    </dialog>
  );
}
