import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  CheckSquare,
  FileSpreadsheet,
  RefreshCw,
  Square,
  Upload,
  XCircle,
} from 'lucide-react'
import { AlertBanner, Badge, PageHeader, Spinner } from '../components/UI'
import api from '../services/api'
import { extractErrorMessage, formatDate, formatINR } from '../utils/format'

const FORMAT_LABELS = {
  google_pay_pdf: 'Google Pay PDF',
  bank_statement_pdf: 'Bank Statement PDF',
  generic_pdf: 'Generic PDF',
  csv_statement: 'CSV Statement',
  xlsx_statement: 'XLSX Statement',
  unsupported_pdf: 'Unrecognized PDF Format',
  unknown_pdf: 'Unreadable PDF',
}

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
    setPreview(null)
    setRows([])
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
    setRows((prev) => prev.map((r, i) => {
      if (i !== idx) return r
      const next = { ...r, ...patch }
      if (patch.transaction_type && patch.transaction_type !== r.transaction_type) {
        // Clear category if type changed so mismatched income/expense category isn't submitted
        next.suggested_category_id = ''
        next.suggested_category_name = null
        next.direction_ambiguous = false
      }
      return next
    }))
  }

  const selectAllReady = () => {
    setRows((prev) => prev.map((r) => (
      r.is_valid && !r.is_duplicate && r.validation_status === 'ready'
        ? { ...r, include: true }
        : r
    )))
  }

  const deselectAll = () => {
    setRows((prev) => prev.map((r) => ({ ...r, include: false })))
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
              transaction_time: r.transaction_time || null,
              title: (r.title || r.description || 'Imported Transaction').trim(),
              amount: r.amount,
              transaction_type: r.transaction_type,
              category_id: r.suggested_category_id || null,
              merchant: r.merchant || null,
              description: r.description || r.title,
              reference_id: r.reference_id || null,
              reference_type: r.reference_type || null,
              account_info: r.account_info || null,
              payment_method: r.payment_method || 'Bank Transfer',
              needs_review: r.validation_status === 'needs_review' && r.categorization_source !== 'user_override',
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

  const resetUpload = () => {
    setPreview(null)
    setRows([])
    setMapping({})
    setError('')
  }

  const selectedCount = rows.filter((r) => r.include && r.is_valid && !r.is_duplicate && Number(r.amount) > 0).length
  const failedExtraction = preview && (preview.summary?.valid_rows || 0) === 0
  const recon = preview?.reconciliation

  return (
    <div className="space-y-6">
      <PageHeader
        title="Import Bank Statement"
        subtitle="Upload Google Pay PDFs, bank statement PDFs, CSV, or XLSX files with duplicate detection and smart review."
      />

      {error && <AlertBanner type="error" onClose={() => setError('')}>{error}</AlertBanner>}
      {result && (
        <AlertBanner
          type={result.imported_count > 0 ? 'success' : 'info'}
          title={result.imported_count > 0 ? 'Import Complete' : 'Import Update'}
        >
          {result.message}
        </AlertBanner>
      )}

      {!preview && !uploading && (
        <label className="card p-10 border-2 border-dashed border-slate-300 dark:border-slate-700 hover:border-blue-500 transition flex flex-col items-center justify-center text-center cursor-pointer">
          <div className="h-14 w-14 rounded-2xl bg-blue-50 dark:bg-blue-950/50 text-blue-600 flex items-center justify-center mb-4">
            <Upload className="h-7 w-7" />
          </div>
          <h3 className="text-lg font-bold">Upload bank or Google Pay statement</h3>
          <p className="text-sm text-slate-500 mt-1 max-w-lg">
            Supports <strong>Google Pay PDF</strong> (multi-page, Paid to / Received from), <strong>Indian Bank Statement PDFs</strong> (Debit/Credit/Balance columns), <strong>.CSV</strong>, and <strong>.XLSX</strong> up to 10 MB.
          </p>
          <span className="btn-primary mt-5">Select Statement File</span>
          <input type="file" accept=".csv,.xlsx,.pdf" className="hidden" onChange={handleUpload} disabled={uploading} />
        </label>
      )}

      {uploading && (
        <div className="card p-8">
          <Spinner label="Detecting statement format, extracting transactions, and checking duplicates..." />
        </div>
      )}

      {preview && !uploading && (
        <div className="space-y-5">
          {/* Extraction failure / warning banners */}
          {failedExtraction ? (
            <AlertBanner
              type="error"
              title={`No Transactions Extracted (${FORMAT_LABELS[preview.statement_format] || preview.extraction_status})`}
            >
              <p>{preview.warning || 'Could not detect any valid transactions in this file.'}</p>
              <p className="mt-2 text-xs opacity-90">
                Try downloading the original selectable-text PDF from Google Pay / your bank, unlocking password-protected files, or exporting as CSV/XLSX.
              </p>
              <div className="mt-3">
                <button onClick={resetUpload} className="btn-secondary py-1.5 px-3 text-xs">
                  Upload Another File
                </button>
              </div>
            </AlertBanner>
          ) : (
            preview.warning && (
              <AlertBanner type="warning" title="Extraction Notice">
                {preview.warning}
              </AlertBanner>
            )
          )}

          {/* Summary bar */}
          <div className="card p-5 flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="font-bold text-slate-900 dark:text-white flex items-center gap-2 flex-wrap">
                <FileSpreadsheet className="h-4 w-4 text-blue-600" />
                <span>{preview.original_filename}</span>
                <Badge variant={failedExtraction ? 'red' : 'blue'}>
                  {FORMAT_LABELS[preview.statement_format] || preview.statement_format}
                </Badge>
              </p>
              <p className="text-xs text-slate-500 mt-1">
                Extraction: <code>{preview.extraction_method}</code>
                {preview.page_count > 1 ? ` · ${preview.page_count} pages` : ''}
                {preview.ocr_used ? ' · OCR used on scanned page(s)' : ''}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Badge variant="slate">{preview.summary.total_rows} detected</Badge>
              <Badge variant="green">{preview.summary.ready_rows ?? selectedCount} ready</Badge>
              {(preview.summary.needs_review_rows || 0) > 0 && (
                <Badge variant="amber">{preview.summary.needs_review_rows} needs review</Badge>
              )}
              <Badge variant="slate">{preview.summary.duplicate_rows} duplicates</Badge>
              {(preview.summary.rejected_rows ?? preview.summary.invalid_rows ?? 0) > 0 && (
                <Badge variant="red">{preview.summary.rejected_rows ?? preview.summary.invalid_rows} rejected</Badge>
              )}
            </div>
          </div>

          {/* Statement Reconciliation Summary */}
          {recon && (
            <div className={`card p-5 border ${recon.status === 'matched' ? 'border-emerald-200 dark:border-emerald-900' : 'border-amber-200 dark:border-amber-900'}`}>
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <h3 className="text-sm font-bold flex items-center gap-2">
                  {recon.status === 'matched' ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                  ) : (
                    <AlertTriangle className="h-4 w-4 text-amber-500" />
                  )}
                  Statement Reconciliation Check
                </h3>
                <Badge variant={recon.status === 'matched' ? 'green' : 'amber'}>
                  {recon.status === 'matched' ? 'Totals Match' : 'Discrepancy Detected'}
                </Badge>
              </div>
              <div className="grid sm:grid-cols-2 gap-4 text-xs">
                {recon.reported_total_debit !== null && (
                  <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 space-y-1">
                    <p className="text-slate-500 font-semibold uppercase">Debits / Money Sent</p>
                    <p>Statement total: <strong>{formatINR(recon.reported_total_debit, { decimals: 2 })}</strong></p>
                    <p>Extracted total: <strong>{formatINR(recon.extracted_total_debit, { decimals: 2 })}</strong></p>
                    {Math.abs(recon.debit_difference || 0) > 1 && (
                      <p className="text-amber-600 font-semibold">Difference: {formatINR(recon.debit_difference, { decimals: 2, showSign: true })}</p>
                    )}
                  </div>
                )}
                {recon.reported_total_credit !== null && (
                  <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 space-y-1">
                    <p className="text-slate-500 font-semibold uppercase">Credits / Money Received</p>
                    <p>Statement total: <strong>{formatINR(recon.reported_total_credit, { decimals: 2 })}</strong></p>
                    <p>Extracted total: <strong>{formatINR(recon.extracted_total_credit, { decimals: 2 })}</strong></p>
                    {Math.abs(recon.credit_difference || 0) > 1 && (
                      <p className="text-amber-600 font-semibold">Difference: {formatINR(recon.credit_difference, { decimals: 2, showSign: true })}</p>
                    )}
                  </div>
                )}
              </div>
              {recon.note && <p className="text-[11px] text-slate-500 mt-2.5">{recon.note}</p>}
            </div>
          )}

          {/* Column mapping editor for CSV/XLSX */}
          {preview.columns?.length > 0 && preview.file_type !== 'pdf' && (
            <div className="card p-5">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-bold">Column Mapping</h3>
                <button onClick={handleRemap} className="btn-secondary py-1.5 px-3 text-xs">
                  <RefreshCw className="h-3.5 w-3.5" /> Re-parse with Mapping
                </button>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
                {['date', 'description', 'debit', 'credit', 'amount', 'type', 'reference_id'].map((field) => (
                  <div key={field}>
                    <label className="label">{field.replace('_', ' ')}</label>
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
          {rows.length > 0 && (
            <div className="card overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2">
                  <button onClick={selectAllReady} className="btn-secondary py-1 px-2.5 text-xs">
                    <CheckSquare className="h-3.5 w-3.5" /> Select All Ready
                  </button>
                  <button onClick={deselectAll} className="btn-secondary py-1 px-2.5 text-xs">
                    <Square className="h-3.5 w-3.5" /> Deselect All
                  </button>
                </div>
                <span className="text-slate-500">
                  Uncertain transactions are unchecked by default — review and tick any rows you want to import.
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 dark:bg-slate-800/60 uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
                    <tr>
                      <th className="px-3 py-3">Import</th>
                      <th className="px-3 py-3">Date / Time</th>
                      <th className="px-3 py-3">Description</th>
                      <th className="px-3 py-3">Type</th>
                      <th className="px-3 py-3 text-right">Amount (₹)</th>
                      <th className="px-3 py-3">Category</th>
                      <th className="px-3 py-3">Status & Notes</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {rows.map((r, idx) => (
                      <tr
                        key={idx}
                        className={
                          r.is_duplicate || !r.is_valid
                            ? 'opacity-60 bg-slate-50/60 dark:bg-slate-900/50'
                            : r.validation_status === 'needs_review'
                            ? 'bg-amber-50/30 dark:bg-amber-950/10'
                            : ''
                        }
                      >
                        <td className="px-3 py-2.5 align-top">
                          <input
                            type="checkbox"
                            disabled={!r.is_valid || r.is_duplicate}
                            checked={Boolean(r.include)}
                            onChange={(e) => updateRow(idx, { include: e.target.checked })}
                          />
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap align-top">
                          <p className="font-medium">{r.transaction_date || 'Invalid'}</p>
                          {r.transaction_time && <p className="text-[10px] text-slate-400">{r.transaction_time}</p>}
                        </td>
                        <td className="px-3 py-2.5 min-w-[220px] align-top space-y-1">
                          <input
                            className="input py-1 px-2 text-xs"
                            disabled={!r.is_valid || r.is_duplicate}
                            value={r.title}
                            onChange={(e) => updateRow(idx, { title: e.target.value })}
                            title={r.description}
                          />
                          {(r.reference_id || r.account_info) && (
                            <p className="text-[10px] text-slate-400 truncate max-w-[260px]">
                              {r.reference_id ? `${r.reference_type === 'upi' ? 'UPI ID' : 'Ref'}: ${r.reference_id}` : ''}
                              {r.reference_id && r.account_info ? ' · ' : ''}
                              {r.account_info || ''}
                            </p>
                          )}
                        </td>
                        <td className="px-3 py-2.5 align-top">
                          <select
                            className="input py-1 px-2 text-xs min-w-[95px]"
                            disabled={!r.is_valid || r.is_duplicate}
                            value={r.transaction_type || 'expense'}
                            onChange={(e) => updateRow(idx, { transaction_type: e.target.value })}
                          >
                            <option value="expense">Expense</option>
                            <option value="income">Income</option>
                          </select>
                        </td>
                        <td className="px-3 py-2.5 text-right align-top">
                          <input
                            type="number"
                            step="0.01"
                            min="0.01"
                            disabled={!r.is_valid || r.is_duplicate}
                            className={`input py-1 px-2 text-xs text-right font-semibold w-28 ${r.transaction_type === 'income' ? 'text-emerald-600' : ''}`}
                            value={r.amount ?? ''}
                            onChange={(e) => updateRow(idx, { amount: e.target.value })}
                          />
                        </td>
                        <td className="px-3 py-2.5 align-top">
                          <select
                            className="input py-1 text-xs min-w-[140px]"
                            disabled={!r.is_valid || r.is_duplicate}
                            value={r.suggested_category_id || ''}
                            onChange={(e) => updateRow(idx, {
                              suggested_category_id: e.target.value,
                              confidence_band: 'high',
                              categorization_source: 'user_override',
                              validation_status: r.direction_ambiguous ? 'needs_review' : 'ready',
                            })}
                          >
                            <option value="">Uncategorized</option>
                            {categories.filter((c) => c.type === r.transaction_type).map((c) => (
                              <option key={c.id} value={c.id}>{c.name}</option>
                            ))}
                          </select>
                        </td>
                        <td className="px-3 py-2.5 align-top min-w-[170px] space-y-1">
                          {r.is_duplicate ? (
                            <>
                              <Badge variant="slate">Duplicate</Badge>
                              {r.dedup_reason && <p className="text-[10px] text-slate-500">{r.dedup_reason}</p>}
                            </>
                          ) : !r.is_valid ? (
                            <Badge variant="red">{r.error || 'Rejected'}</Badge>
                          ) : r.validation_status === 'needs_review' ? (
                            <>
                              <Badge variant="amber">Needs Review</Badge>
                              {r.review_reasons?.map((reason, ri) => (
                                <p key={ri} className="text-[10px] text-amber-700 dark:text-amber-300 leading-tight">{reason}</p>
                              ))}
                            </>
                          ) : (
                            <Badge variant="green">Ready ({Math.round(Number(r.confidence) * 100)}%)</Badge>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="p-4 border-t border-slate-100 dark:border-slate-800 flex flex-wrap justify-between items-center gap-3">
                <span className="text-xs text-slate-500">
                  Selected for import: <strong>{selectedCount}</strong> transaction(s)
                </span>
                <div className="flex flex-wrap gap-3">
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
