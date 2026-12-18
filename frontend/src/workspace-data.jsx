export function Loading({ result, children }) {
  if (result.loading) return <div className="panel loading-panel" role="status">Loading…</div>
  if (result.error) return <p className="inline-error" role="alert">{result.error}</p>
  return children(result.data)
}

export function Pagination({ page, rows, onChange }) {
  return (
    <nav className="pagination" aria-label="Pagination">
      <button className="secondary-button" type="button" disabled={page === 0} onClick={() => onChange(page - 1)}>Previous</button>
      <span>Page {page + 1}</span>
      <button className="secondary-button" type="button" disabled={rows < 50} onClick={() => onChange(page + 1)}>Next</button>
    </nav>
  )
}

export function DataTable({ title, columns, rows, empty = 'No records found.' }) {
  return (
    <section className="panel data-panel">
      {title && <h2>{title}</h2>}
      {rows.length === 0 ? <p className="empty-message">{empty}</p> : (
        <div className="table-scroll">
          <table>
            <thead><tr>{columns.map(([label]) => <th key={label} scope="col">{label}</th>)}</tr></thead>
            <tbody>{rows.map(row => <tr key={row.id ?? row.key}>{columns.map(([label, getter]) =>
              <td key={label}>{typeof getter === 'function' ? getter(row) : row[getter]}</td>)}</tr>)}</tbody>
          </table>
        </div>
      )}
    </section>
  )
}

export function Status({ state }) {
  return state.error ? <p className="inline-error" role="alert">{state.error}</p> :
    state.notice ? <p className="inline-success" role="status">{state.notice}</p> : null
}
