import {
  useEffect,
  useRef,
  useState,
  type ReactNode,
  type FormEventHandler,
} from "react";
import { useLanguage } from "./language";

// Browser validation bubbles follow the OS language, even on an English page.
// Keep native constraints and focus the first invalid control ourselves.
export function ValidatedForm({
  children,
  onSubmit,
}: {
  children: ReactNode;
  onSubmit: FormEventHandler<HTMLFormElement>;
}) {
  const { t } = useLanguage();
  const [error, setError] = useState<"requiredField" | "nonBlank">();
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    const dialog = form.current?.closest("dialog");
    const clear = () => setError(undefined);
    dialog?.addEventListener("close", clear);
    return () => dialog?.removeEventListener("close", clear);
  }, []);
  return (
    <form
      ref={form}
      onSubmit={onSubmit}
      onInput={() => setError(undefined)}
      onReset={() => setError(undefined)}
      onInvalid={(event) => {
        event.preventDefault();
        const first =
          event.currentTarget.querySelector<HTMLInputElement>("input:invalid");
        if (!first || event.target !== first) return;
        setError(first.validity.patternMismatch ? "nonBlank" : "requiredField");
        first.focus();
      }}
    >
      {children}
      {error && <p role="alert">{t(error)}</p>}
    </form>
  );
}
