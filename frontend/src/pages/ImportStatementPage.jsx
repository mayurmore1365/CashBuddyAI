import { useEffect, useState } from 'react'
import { CheckCircle2, FileSpreadsheet, RefreshCw, Upload, XCircle } from 'lucide-react'
import { AlertBanner, Badge, PageHeader, Spinner } from '../components/UI'
import api from '../services/api'
import { extractErrorMessage, formatDate, formatINR } from '../utils/format'

export default function ImportStatementPage() {
  const [categories, setCategories] = useState([])
  const [history, setHistory] = useState([])
  const [preview, setPreview] = useState(null)
  const [rows, setRows] = useState([])
  const [mapping, setMapping] = useState({})
  const [uploading, setUploading] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)

  const loadMeta = async () => {
    try {
      const [c, h] = await Promise.all([api.get('/categories'), api.get('/imports/history')])
      setCategories(c.data)
      setHistory(h.data)
    } catch {
      // silent
    }
  }

  useEffect(() => { loadMeta() }, [])

  const handleUpload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setError('')
    setResult(null)
    setUploading(true)
    try {
      const formData = new FormData()
      formData.append('file', file)
      const { data } = await api.post('/imports/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setPreview(data)
      setRows(data.rows || [])
      setMapping(data.column_mapping || {})
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setUploading(false)
      e.target.value = ''
    }
  }

  const handleRemap = async () => {
    if (!preview) return
    setError('')
    setUploading(true)
    try {
      const { data } = await api.post('/imports/preview', {
        statement_id: preview.statement_id,
        column_mapping: mapping,
      })
      setPreview(data)
      setRows(data.rows || [])
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setUploading(false)
    }
  }

  const updateRow = (idx, patch) => {
    setRows((prev) => prev.map((r, i) => (i === idx ? { ...r, ...patch } : r)))
  }

  const handleConfirm = async (cancel = false) => {
    if (!preview) return
    setConfirming(true)
    setError('')
    try {
      const selected = cancel
        ? []
        : rows
            .filter((r) => r.include && r.is_valid && !r.is_duplicate && r.transaction_date && Number(r.amount) > 0)
            .map((r) => ({
              transaction_date: r.transaction_date,
              title: r.title,
              amount: r.amount,
              transaction_type: r.transaction_type,
              category_id: r.suggested_category_id || null,
              merchant: r.merchant,
              description: r.description,
              needs_review: r.confidence_band !== 'high',
              categorization_source: r.categorization_source,
              categorization_confidence: r.confidence,
            }))
      const { data } = await api.post('/imports/confirm', {
        statement_id: preview.statement_id,
        rows: selected,
        cancel,
      })
      setResult(data)
      setPreview(null)
      setRows([])
      loadMeta()
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setConfirming(false)
    }
  }

  const selectedCount = rows.filter((r) => r.include && r.is_valid && !r.is_duplicate).length

  return (
    <div className="space-y-6">
      <PageHeader
        title="Import Bank Statement"
        subtitle="Upload CSV, XLSX, or text-based PDF bank statements with automatic duplicate detection and AI categorization."
      />

      {error && <AlertBanner type="error" onClose={() => setError('')}>{error}</AlertBanner>}
      {result && <AlertBanner type="success" title="Import Complete">{result.message}</AlertBanner>}

      {!preview && (
        <label className="card p-10 border-2 border-dashed border-slate-300 dark:border-slate-700 hover:border-blue-500 transition flex flex-col items-center justify-center text-center cursor-pointer">
          <div className="h-14 w-14 rounded-2xl bg-blue-50 dark:bg-blue-950/50 text-blue-600 flex items-center justify-center mb-4">
            <Upload className="h-7 w-7" />
          </div>
          <h3 className="text-lg font-bold">Upload bank statement</h3>
          <p className="text-sm text-slate-500 mt-1 max-w-md">
            Supports <strong>.CSV</strong>, <strong>.XLSX</strong>, and text-based <strong>.PDF</strong> up to 10 MB. Handles debit/credit columns, signed amounts, and varied Indian bank date formats.
          </p>
          <span className="btn-primary mt-5">
            {uploading ? 'Parsing statement...' : 'Select File'}
          </span>
          <input type="file" accept=".csv,.xlsx,.pdf" className="hidden" onChange={handleUpload} disabled={uploading} />
        </label>
      )}

      {uploading && <Spinner label="Parsing and categorizing your bank statement..." />}

      {preview && !uploading && (
        <div className="space-y-5">
          {preview.warning && <AlertBanner type="warning" title="Extraction Notice">{preview.warning}</AlertBanner>}

          {/* Summary bar */}
          <div className="card p-5 flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="font-bold text-slate-900 dark:text-white flex items-center gap-2">
                <FileSpreadsheet className="h-4 w-4 text-blue-600" /> {preview.original_filename}
              </p>
              <p className="text-xs text-slate-500 mt-0.5">Method: {preview.extraction_method}</p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Badge variant="slate">{preview.summary.total_rows} total</Badge>
              <Badge variant="green">{selectedCount} ready</Badge>
              <Badge variant="amber">{preview.summary.duplicate_rows} duplicates skipped</Badge>
              {preview.summary.invalid_rows > 0 && <Badge variant="red">{preview.summary.invalid_rows} invalid</Badge>}
            </div>
          </div>

          {/* Column mapping editor */}
          {preview.columns?.length > 0 && preview.file_type !== 'pdf' && (
            <div className="card p-5">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-bold">Column Mapping</h3>
                <button onClick={handleRemap} className="btn-secondary py-1.5 px-3 text-xs">
                  <RefreshCw className="h-3.5 w-3.5" /> Re-parse with Mapping
                </button>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
                {['date', 'description', 'debit', 'credit', 'amount', 'type'].map((field) => (
                  <div key={field}>
                    <label className="label">{field}</label>
                    <select
                      className="input py-1.5 text-xs"
                      value={mapping[field] || ''}
                      onChange={(e) => setMapping({ ...mapping, [field]: e.target.value || null })}
                    >
                      <option value="">(None)</option>
                      {preview.columns.map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Preview table */}
          <div className="card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 dark:bg-slate-800/60 uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
                  <tr>
                    <th className="px-3 py-3">Import</th>
                    <th className="px-3 py-3">Date</th>
                    <th className="px-3 py-3">Description</th>
                    <th className="px-3 py-3">Type</th>
                    <th className="px-3 py-3 text-right">Amount</th>
                    <th className="px-3 py-3">Suggested Category</th>
                    <th className="px-3 py-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {rows.map((r, idx) => (
                    <tr key={idx} className={r.is_duplicate || !r.is_valid ? 'opacity-55 bg-slate-50/50 dark:bg-slate-900/50' : ''}>
                      <td className="px-3 py-2.5">
                        <input
                          type="checkbox"
                          disabled={!r.is_valid || r.is_duplicate}
                          checked={r.include}
                          onChange={(e) => updateRow(idx, { include: e.target.checked })}
                        />
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">{r.transaction_date || 'Invalid'}</td>
                      <td className="px-3 py-2.5 max-w-xs truncate" title={r.description}>{r.description}</td>
                      <td className="px-3 py-2.5 capitalize">{r.transaction_type}</td>
                      <td className={`px-3 py-2.5 text-right font-semibold whitespace-nowrap ${r.transaction_type === 'income' ? 'text-emerald-600' : ''}`}>
                        {r.amount ? formatINR(r.amount, { decimals: 2 }) : '—'}
                      </td>
                      <td className="px-3 py-2.5">
                        <select
                          className="input py-1 text-xs min-w-[140px]"
                          value={r.suggested_category_id || ''}
                          onChange={(e) => updateRow(idx, { suggested_category_id: e.target.value, confidence_band: 'high', categorization_source: 'user_override' })}
                        >
                          <option value="">Uncategorized</option>
                          {categories.filter((c) => c.type === r.transaction_type).map((c) => (
                            <option key={c.id} value={c.id}>{c.name}</option>
                          ))}
                        </select>
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        {r.is_duplicate ? (
                          <Badge variant="amber">Duplicate</Badge>
                        ) : !r.is_valid ? (
                          <Badge variant="red">{r.error || 'Invalid'}</Badge>
                        ) : (
                          <Badge variant={r.confidence_band === 'high' ? 'green' : r.confidence_band === 'medium' ? 'blue' : 'amber'}>
                            {r.confidence_band} ({Math.round(Number(r.confidence) * 100)}%)
                          </Badge>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="p-4 border-t border-slate-100 dark:border-slate-800 flex flex-wrap justify-end gap-3">
              <button disabled={confirming} onClick={() => handleConfirm(true)} className="btn-secondary">
                <XCircle className="h-4 w-4" /> Cancel Import
              </button>
              <button disabled={confirming || selectedCount === 0} onClick={() => handleConfirm(false)} className="btn-emerald">
                <CheckCircle2 className="h-4 w-4" /> {confirming ? 'Importing...' : `Confirm Import (${selectedCount})`}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Import History */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <h2 className="text-base font-bold">Import History</h2>
        </div>
        {history.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-400">No bank statement imports yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">File</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Imported</th>
                  <th className="px-4 py-3 text-right">Duplicates</th>
                  <th className="px-4 py-3 text-right">Failed</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {history.map((b) => (
                  <tr key={b.id}>
                    <td className="px-4 py-3 text-slate-500 whitespace-nowrap">{formatDate(b.created_at)}</td>
                    <td className="px-4 py-3 font-medium">{b.original_filename || 'Statement'}</td>
                    <td className="px-4 py-3">
                      <Badge variant={b.status === 'completed' ? 'green' : b.status === 'cancelled' ? 'slate' : 'amber'}>{b.status}</Badge>
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-emerald-600">{b.imported_count}</td>
                    <td className="px-4 py-3 text-right text-slate-500">{b.duplicate_count}</td>
                    <td className="px-4 py-3 text-right text-red-500">{b.failed_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
