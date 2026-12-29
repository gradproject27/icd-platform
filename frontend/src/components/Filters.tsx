/** One drop-down filter. The empty value means "All". */
export function SelectFilter({
  label,
  value,
  options,
  onChange,
  all = "All",
}: {
  label: string;
  value: string;
  options: readonly (readonly [value: string, label: string])[];
  onChange: (value: string) => void;
  all?: string;
}) {
  return (
    <label>
      {label}{" "}
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">{all}</option>
        {options.map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

export function SearchFilter({ name, label, value, onSearch }: { name: string; label: string; value: string; onSearch: (text: string) => void }) {
  return (
    <form
      role="search"
      aria-label={name}
      onSubmit={(event) => {
        event.preventDefault();
        onSearch(String(new FormData(event.currentTarget).get("q") ?? "").trim());
      }}
    >
      <label>
        {label} <input key={value} name="q" type="search" defaultValue={value} />
      </label>{" "}
      <button type="submit">Find</button>
    </form>
  );
}
