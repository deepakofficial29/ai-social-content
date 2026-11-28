import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Cpu, Globe, Play, AlertCircle } from 'lucide-react'
import { getEvaluationDataset, listEvaluationRuns, startEvaluation, getRealEvaluationDataset, startRealEvaluation } from '../api/evaluation'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

export default function Evaluation() {
  const [activeBenchmark, setActiveBenchmark] = useState<'synthetic' | 'real'>('synthetic')
  const [selectedProvider, setSelectedProvider] = useState<'mock' | 'hf-hosted' | 'hf-local' | 'open-source'>('mock')
  const [modelId, setModelId] = useState<string>('')
  const [liveMode, setLiveMode] = useState<boolean>(false)

  const syntheticDataset = useQuery({ queryKey: ['evaluation-dataset'], queryFn: getEvaluationDataset })
  const realDataset = useQuery({ queryKey: ['real-evaluation-dataset'], queryFn: getRealEvaluationDataset, enabled: activeBenchmark === 'real' })
  const runs = useQuery({ queryKey: ['evaluation-runs'], queryFn: listEvaluationRuns })

  const start = useMutation({
    mutationFn: () => {
      if (activeBenchmark === 'real') {
        return startRealEvaluation(selectedProvider, modelId.trim() || undefined, liveMode)
      }
      return startEvaluation(selectedProvider, modelId.trim() || undefined, liveMode)
    },
    onSuccess: () => runs.refetch(),
  })

  if (syntheticDataset.isLoading || runs.isLoading) return <LoadingState label="Loading evaluation workspace…" />
  if (syntheticDataset.isError) return <ErrorState error={syntheticDataset.error as Error} onRetry={() => syntheticDataset.refetch()} />
  if (runs.isError) return <ErrorState error={runs.error as Error} onRetry={() => runs.refetch()} />

  const getExecutionBadge = (mode?: string) => {
    switch (mode) {
      case 'hosted':
        return <span className="inline-flex items-center rounded bg-indigo-100 px-2 py-0.5 text-xs font-semibold uppercase text-indigo-800">HOSTED OSS</span>
      case 'local':
        return <span className="inline-flex items-center rounded bg-teal-100 px-2 py-0.5 text-xs font-semibold uppercase text-teal-800">LOCAL OSS</span>
      case 'fallback':
        return <span className="inline-flex items-center rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold uppercase text-amber-800">FALLBACK (OFFLINE)</span>
      case 'failed':
        return <span className="inline-flex items-center rounded bg-rose-100 px-2 py-0.5 text-xs font-semibold uppercase text-rose-800">FAILED</span>
      default:
        return <span className="inline-flex items-center rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold uppercase text-slate-700">MOCK (SIMULATED)</span>
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-950">AI Model Evaluation</h1>
          <p className="mt-1 text-sm text-slate-500">
            Transparent open-source model benchmarking with reproducible grounding verification.
          </p>
        </div>
      </div>

      {/* Benchmark Type Toggle */}
      <div className="flex border-b border-slate-200">
        <button
          className={`border-b-2 px-4 py-2 text-sm font-medium ${
            activeBenchmark === 'synthetic'
              ? 'border-indigo-600 text-indigo-600'
              : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-700'
          }`}
          onClick={() => setActiveBenchmark('synthetic')}
        >
          Synthetic Benchmark Dataset (50 Samples)
        </button>
        <button
          className={`border-b-2 px-4 py-2 text-sm font-medium ${
            activeBenchmark === 'real'
              ? 'border-indigo-600 text-indigo-600'
              : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-700'
          }`}
          onClick={() => setActiveBenchmark('real')}
        >
          Real-Media Benchmark Dataset (Fail-Closed)
        </button>
      </div>

      {/* Execution Control Panel */}
      <section className="panel p-5">
        <h2 className="font-semibold text-slate-900">Run {activeBenchmark === 'real' ? 'Real-Media' : 'Synthetic'} Benchmark</h2>
        <p className="mt-1 text-xs text-slate-500">
          Select open-source model execution mode. Live execution connects to actual model weights; mock mode uses deterministic simulation.
        </p>

        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="block text-xs font-medium text-slate-700">Provider & Target</label>
            <select
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
              value={selectedProvider}
              onChange={(e) => setSelectedProvider(e.target.value as any)}
            >
              <option value="mock">Mock Baseline (Deterministic)</option>
              <option value="hf-hosted">HF Hosted (Qwen2-VL / Qwen2.5 API)</option>
              <option value="hf-local">HF Local (On-Device PyTorch)</option>
              <option value="open-source">Open-Source Router (Auto-select)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">Model Identifier (Optional)</label>
            <input
              type="text"
              placeholder={selectedProvider === 'hf-local' ? 'HuggingFaceTB/SmolVLM-Instruct' : 'Qwen/Qwen2.5-1.5B-Instruct'}
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
              value={modelId}
              onChange={(e) => setModelId(e.target.value)}
            />
          </div>

          <div className="flex flex-col justify-end">
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                checked={liveMode}
                disabled={selectedProvider === 'mock'}
                onChange={(e) => setLiveMode(e.target.checked)}
              />
              <span>Enable live model inference</span>
            </label>
            <span className="mt-1 text-[11px] text-slate-500">
              {liveMode ? 'Requires HF_TOKEN or local weights' : 'Runs in deterministic test harness'}
            </span>
          </div>

          <div className="flex items-end">
            <button
              className="btn-primary w-full justify-center"
              type="button"
              disabled={start.isPending}
              onClick={() => start.mutate()}
            >
              {start.isPending ? (
                <>Running…</>
              ) : (
                <>
                  <Play size={16} /> Run Evaluation
                </>
              )}
            </button>
          </div>
        </div>

        {start.isError && (
          <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
            {(start.error as Error).message}
          </div>
        )}
      </section>

      {/* Dataset Overview */}
      <section className="panel p-5">
        <h2 className="font-semibold text-slate-900">Benchmark Dataset Status</h2>
        <p className="mt-1 text-sm text-slate-500">
          {activeBenchmark === 'real'
            ? `${realDataset.data?.length || 0} real-media manifest samples registered. Real evaluation enforces verified fixtures and CC/public-domain licenses.`
            : `${syntheticDataset.data?.length || 0} synthetic samples loaded for fast reproducible regression testing.`}
        </p>
        <div className="mt-3 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
          <AlertCircle size={16} className="mt-0.5 shrink-0" />
          <span>
            <strong>Evaluation Metric Notice:</strong> Grounding rate is strictly verified against observable facts. Semantic and context relevance metrics utilize lexical word-overlap heuristics.
          </span>
        </div>
      </section>

      {/* Runs History */}
      {!runs.data?.length ? (
        <EmptyState title="No evaluation runs" description="Start an evaluation run to record benchmark accuracy." />
      ) : (
        <div className="grid gap-4">
          {runs.data.map((run) => (
            <article key={run.run_id} className="panel p-5">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-semibold uppercase tracking-wide ${
                        run.dataset_type === 'real' || run.result_type?.startsWith('real')
                          ? 'bg-emerald-100 text-emerald-800'
                          : 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {run.dataset_type === 'real' || run.result_type?.startsWith('real') ? <Globe size={12} /> : <Cpu size={12} />}
                      {run.dataset_type === 'real' || run.result_type?.startsWith('real') ? 'REAL MEDIA' : 'SYNTHETIC'}
                    </span>
                    {getExecutionBadge(run.execution_mode || (run.result_type === 'mock' ? 'mock' : undefined))}
                    <span className="text-xs font-medium text-slate-600">
                      {run.provider} / {run.model_id}
                    </span>
                    {run.actual_provider && run.actual_provider !== run.provider && (
                      <span className="text-xs text-slate-400">
                        (Actual: {run.actual_provider} / {run.actual_model})
                      </span>
                    )}
                  </div>
                  <h2 className="mt-1 text-base font-semibold text-slate-900">
                    {run.sample_results.length} samples evaluated
                  </h2>
                </div>
                <span className="self-start rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600 sm:self-auto">
                  {run.completed_at ? 'Completed' : 'Running'}
                </span>
              </div>

              <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {Object.entries(run.aggregate_metrics).map(([name, value]) => (
                  <div key={name} className="rounded-lg border border-slate-200 p-3">
                    <div className="text-xs uppercase text-slate-500">{name.replaceAll('_', ' ')}</div>
                    <div className="mt-1 text-lg font-semibold text-slate-900">
                      {typeof value === 'number' ? (value * 100).toFixed(1) + '%' : value}
                    </div>
                  </div>
                ))}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
