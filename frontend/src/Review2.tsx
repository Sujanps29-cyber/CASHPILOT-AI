import React, { useEffect, useState } from 'react';
import type { RequestFn } from './api';
import { Badge, Banner, Card, HelpBox, MetricCard, PageHeader } from './components/ui';
import type { TabId } from './types';

type Props = {
  business: { id: number; name: string; currency: string };
  request: RequestFn;
  onTabChange: (tab: TabId) => void;
};

export default function Review2({ business, request, onTabChange }: Props) {
  const [data, setData] = useState<any>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    setBusy(true);
    setError('');
    request<any>(`/business/${business.id}/review/summary`)
      .then((res) => {
        if (active) setData(res);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : 'Failed to load review summary');
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, [business.id]);

  return (
    <section className="card-stack">
      <PageHeader
        eyebrow="Academic Evaluation · Research Mode"
        title="Academic Review & System Integration"
        subtitle={`Assessment rubric coverage, 11-stage AI pipeline, algorithm inventory, and knowledge reasoning for ${business.name} (${business.currency}).`}
      />

      <HelpBox>
        This page summarizes all Data Science, Machine Learning, Knowledge Reasoning, Optimization, and Simulation modules for academic review and viva presentation using live backend computations.
      </HelpBox>

      {busy && <Banner tone="mint" role="status">Loading academic review summary…</Banner>}
      {error && <Banner tone="danger" role="alert">{error}</Banner>}

      {data && (
        <>
          <div className="metrics-grid">
            <MetricCard
              label="Rubric criteria verified"
              value={`${data.coverage_matrix.filter((c: any) => c.verified).length} / ${data.coverage_matrix.length}`}
              tone="mint"
            />
            <MetricCard
              label="Knowledge entities / rules"
              value={`${data.knowledge.entities.length} / ${data.knowledge.total_rules}`}
              hint={`${data.knowledge.triggered_count} rule(s) triggered on this business`}
            />
            <MetricCard
              label="Algorithms & solvers"
              value={String(data.algorithms.length)}
              hint={`${data.pipeline.length}-stage integrated pipeline`}
            />
          </div>

          <Card title="Assessment rubric coverage matrix" subtitle="Live computed outputs linked directly to modules">
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Track</th>
                    <th>Criterion</th>
                    <th>Modules</th>
                    <th>Measured Output</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {data.coverage_matrix.map((row: any) => (
                    <tr key={row.criterion}>
                      <td>{row.track}</td>
                      <td className="wrap-cell">{row.criterion}</td>
                      <td><code>{row.module}</code></td>
                      <td className="wrap-cell">{row.computed_output}</td>
                      <td>
                        <Badge tone={row.verified ? 'positive' : 'warning'}>
                          {row.verified ? 'Verified' : 'Check'}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card title="11-stage system integration pipeline" subtitle="End-to-end architecture connecting data, ML, optimization, and reasoning">
            <div className="pipeline-grid">
              {data.pipeline.map((step: any) => (
                <div key={step.stage} className="pipeline-step">
                  <strong>{step.stage}</strong>
                  <small><code>{step.module}</code></small>
                  <small>{step.storage}</small>
                </div>
              ))}
            </div>
          </Card>

          <Card title="Algorithm inventory & suitability" subtitle="Supervised ML, Unsupervised ML, Explainability, Forecasting, Optimization, and Symbolic Rules">
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Algorithm</th>
                    <th>Paradigm</th>
                    <th>Purpose</th>
                    <th>Evaluation</th>
                  </tr>
                </thead>
                <tbody>
                  {data.algorithms.map((alg: any) => (
                    <tr key={alg.name}>
                      <td className="wrap-cell"><strong>{alg.name}</strong><br /><small><code>{alg.module}</code></small></td>
                      <td>{alg.paradigm}</td>
                      <td className="wrap-cell">{alg.purpose}</td>
                      <td className="wrap-cell">{alg.evaluation}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card
            title="Methodological caveats & model honesty"
            actions={
              <button type="button" className="secondary sm" onClick={() => onTabChange('AI Predictions')}>
                Open AI Predictions & Experiments
              </button>
            }
          >
            <ul style={{ margin: 0, paddingLeft: 18, color: 'var(--text-secondary)' }}>
              {(data.evaluations?.caveats || []).map((c: string) => (
                <li key={c} style={{ marginBottom: 6 }}>{c}</li>
              ))}
            </ul>
          </Card>
        </>
      )}
    </section>
  );
}
