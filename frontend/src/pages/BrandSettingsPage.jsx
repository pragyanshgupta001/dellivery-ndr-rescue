import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../auth/AuthContext";
import { brandsApi } from "../api/brands";
import "../styles/brand-settings.css";

const ACTIONS = [
  ["REATTEMPT", "Re-attempt scheduling"],
  ["UPDATE_ADDRESS", "Address correction"],
  ["SWITCH_TO_PREPAID", "COD to prepaid conversion"],
  ["CONFIRM_RTO", "Return-to-origin confirmation"],
];
const LANGUAGES = [
  ["en", "English"], ["hi", "Hindi"], ["hinglish", "Hinglish"], ["ta", "Tamil"],
];
const TONES = [
  ["professional", "Professional"], ["friendly", "Friendly"], ["concise", "Concise"],
];
const PREVIEW = {
  professional: "Hello! This is Dellivery delivery support.",
  friendly: "Hello! Dellivery delivery support here. We're happy to help.",
  concise: "Dellivery delivery support.",
};

function makeDraft(config) {
  // Invalid stored policy requires deliberate repair; do not default to all actions.
  const policy = config.policy || { tone: "professional", allowed_actions: [], languages: ["en"] };
  return {
    tone: policy.tone,
    actions: ACTIONS.map(([key]) => key).filter((key) => policy.allowed_actions.includes(key)),
    languages: [...policy.languages],
  };
}

function toggle(items, item) {
  return items.includes(item) ? items.filter((value) => value !== item) : [...items, item];
}

function PolicyEditor({ config, token, onDirty, onBusy, onSaved, onReload, onUnauthorized }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState(() => makeDraft(config));
  const initial = makeDraft(config);
  const normalized = (value) => JSON.stringify({
    tone: value.tone,
    actions: [...value.actions].sort(),
    languages: value.languages,
  });
  const dirty = normalized(draft) !== normalized(initial) || !config.valid;
  const guard = useRef(false);

  const save = useMutation({
    mutationFn: () => brandsApi.save(token, config.brand, {
      tone: draft.tone,
      allowed_actions: [...draft.actions, "OPT_OUT"],
      languages: draft.languages,
      expected_revision: config.revision,
    }),
    retry: false,
    onSuccess: (updated) => {
      queryClient.setQueryData(["ops", "brand-config", config.brand], updated);
      queryClient.invalidateQueries({ queryKey: ["ops", "brands"] });
      onSaved(updated.brand);
    },
    onError: (error) => {
      if (error?.status === 401) onUnauthorized();
    },
    onSettled: () => {
      guard.current = false;
      onBusy(false);
    },
  });

  useEffect(() => {
    onDirty(dirty);
  }, [dirty, onDirty]);

  const mustReload = save.isError &&
    (save.error?.status === 409 || !save.error?.status || save.error?.status >= 500);
  const disabled = save.isPending || mustReload;

  function submit(event) {
    event.preventDefault();
    if (guard.current || disabled || !dirty || !draft.languages.length) return;
    guard.current = true;
    onBusy(true);
    save.mutate();
  }

  return (
    <form className="brand-policy" onSubmit={submit}>
      <div className="brand-policy-title">
        <div>
          <h2>{config.brand}</h2>
          <p>{config.configured ? "Custom configuration" : "Using default policy"}</p>
        </div>
        <span className={config.valid ? "brand-tag" : "brand-tag brand-tag-alert"}>
          {config.valid ? (config.configured ? "Custom" : "Default") : "Repair required"}
        </span>
      </div>

      {!config.valid && (
        <p role="alert" className="brand-warning">
          The stored policy is invalid. Review every setting and save a valid policy.
          Automated recovery is restricted until it is repaired.
        </p>
      )}

      <fieldset disabled={disabled}>
        <legend>Communication tone</legend>
        <div className="brand-tone-options">
          {TONES.map(([key, label]) => (
            <label key={key} className={draft.tone === key ? "brand-tone selected" : "brand-tone"}>
              <input type="radio" name="tone" value={key} checked={draft.tone === key}
                onChange={() => setDraft((prev) => ({ ...prev, tone: key }))} />
              {label}
            </label>
          ))}
        </div>
        <div className="brand-preview">
          <span>Illustrative English tone preview</span>
          <p>{PREVIEW[draft.tone]}</p>
        </div>
        <p className="brand-hint">Confirmation and safety messages always use approved wording.</p>
      </fieldset>

      <fieldset disabled={disabled}>
        <legend>Allowed recovery actions</legend>
        <div className="brand-options">
          {ACTIONS.map(([key, label]) => (
            <label key={key} className="brand-option">
              <input type="checkbox" checked={draft.actions.includes(key)}
                onChange={() => setDraft((prev) => ({ ...prev, actions: toggle(prev.actions, key) }))} />
              <span>{label}</span>
            </label>
          ))}
          <label className="brand-option brand-mandatory">
            <input type="checkbox" checked disabled />
            <span>Opt-out (STOP) <small>Mandatory</small></span>
          </label>
        </div>
        {!draft.actions.length && <p className="brand-warning">Automated recovery will hand off to operations.</p>}
      </fieldset>

      <fieldset disabled={disabled}>
        <legend>Supported languages</legend>
        <div className="brand-options language-options">
          {LANGUAGES.map(([key, label]) => (
            <label key={key} className="brand-option">
              <input type="checkbox" checked={draft.languages.includes(key)}
                onChange={() => setDraft((prev) => ({ ...prev, languages: toggle(prev.languages, key) }))} />
              <span>{label}</span>
            </label>
          ))}
        </div>
        {!draft.languages.length && <p role="alert" className="brand-warning">Select at least one language.</p>}
        <p className="brand-hint">
          Default: {draft.languages.includes("en") ? "English" :
            LANGUAGES.find(([key]) => key === draft.languages[0])?.[1] || "None"}.
          Unsupported customer languages require human handling.
        </p>
      </fieldset>

      {save.isError && (
        <div role="alert" className="brand-warning">
          {save.error?.status === 409
            ? "Another operator changed this policy. Reload before saving."
            : mustReload
              ? "The save result is uncertain. Reload to check the stored policy before trying again."
              : "Could not save the policy. Check the settings and try again."}
        </div>
      )}

      <div className="brand-footer">
        <p>Changes affect new proposals and authorizations. Previously prepared actions keep their original idempotency key.</p>
        <div className="brand-buttons">
          <button type="button" className="brand-secondary" disabled={save.isPending}
            onClick={() => {
              if (!dirty || window.confirm("Discard unsaved changes and reload?")) onReload();
            }}>Reload saved policy</button>
          <button type="submit" className="brand-primary"
            disabled={disabled || !dirty || !draft.languages.length}>
            {save.isPending ? "Saving…" : "Save configuration"}
          </button>
        </div>
      </div>
    </form>
  );
}

export default function BrandSettingsPage() {
  const { token, logout } = useAuth();
  const [selected, setSelected] = useState("");
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [editorVersion, setEditorVersion] = useState(0);

  const brands = useQuery({
    queryKey: ["ops", "brands"],
    queryFn: ({ signal }) => brandsApi.list(token, signal),
    enabled: !!token,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const list = brands.data || [];
  const brand = list.some((item) => item.brand === selected) ? selected : list[0]?.brand || "";
  const config = useQuery({
    queryKey: ["ops", "brand-config", brand],
    queryFn: ({ signal }) => brandsApi.get(token, brand, signal),
    enabled: !!token && !!brand,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    staleTime: 0,
  });

  useEffect(() => {
    if (brands.error?.status === 401 || config.error?.status === 401) logout();
  }, [brands.error, config.error, logout]);

  return (
    <section className="brand-settings">
      <header className="brand-heading">
        <h1>Brand configuration</h1>
        <p>Manage delivery recovery policies for imported brands.</p>
      </header>
      {brands.isPending ? <p role="status">Loading brands…</p> : brands.isError ? (
        <div className="brand-warning" role="alert">Could not load brands.{" "}
          <button className="brand-secondary" type="button" onClick={() => brands.refetch()}>Retry</button>
        </div>
      ) : !list.length ? <p>No imported brands yet. Import NDR events first.</p> : (
        <>
          <div className="brand-picker">
            <label htmlFor="brand-picker">Brand</label>
            <select id="brand-picker" value={brand} disabled={saving || config.isFetching}
              onChange={(event) => {
                if (dirty && !window.confirm("Discard unsaved changes?")) return;
                setSelected(event.target.value);
                setDirty(false);
                setNotice("");
              }}>
              {list.map((item) => (
                <option key={item.brand} value={item.brand}>
                  {item.brand}{item.configured ? " (custom)" : ""}
                </option>
              ))}
            </select>
          </div>

          {notice && <p className="brand-success" role="status">{notice}</p>}

          {config.isPending || config.isFetching ? <p role="status">Loading configuration…</p>
            : config.isError ? (
              <div className="brand-warning" role="alert">Could not load configuration.{" "}
                <button className="brand-secondary" type="button" onClick={() => config.refetch()}>Retry</button>
              </div>
            ) : config.data && (
              <PolicyEditor key={brand + ":" + config.data.revision + ":" + editorVersion}
                config={config.data} token={token} onDirty={setDirty} onBusy={setSaving}
                onSaved={(name) => { setNotice("Configuration saved for " + name + "."); setDirty(false); }}
                onUnauthorized={logout}
                onReload={async () => {
                  setNotice("");
                  const result = await config.refetch();
                  if (result.isSuccess) {
                    setEditorVersion((n) => n + 1);
                    setDirty(false);
                  }
                }} />
            )}
        </>
      )}
    </section>
  );
}
