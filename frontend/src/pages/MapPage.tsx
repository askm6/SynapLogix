/**
 * Map screen: the route map and the truck simulator of one run, on their own page.
 * Keeping them apart from Results means the heavy map only loads when it is opened, and nothing
 * else on the page re-renders while the simulation plays. A finished run is loaded once and never
 * requested again (see useRun).
 */
import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { BarChart3, RotateCcw } from 'lucide-react';
import {
  Badge,
  Button,
  ButtonLink,
  Card,
  Empty,
  Field,
  Notice,
  PageHeader,
  Select,
  Spinner,
} from '@/components/ui';
import { Simulator } from '@/features/map/Simulator';
import { useDestinations, useRun, useRuns } from '@/hooks/queries';
import { useI18n } from '@/i18n';
import { useUi } from '@/app/store';
import { buildTimelines } from '@/lib/simulation';
import { useRoadTimelines } from '@/features/map/useRoadTimelines';

/** Map height that fills the window below the header and the simulator controls. */
function useMapHeight(): number {
  const compute = () => Math.max(420, Math.round(window.innerHeight - 340));
  const [height, setHeight] = useState(compute);
  useEffect(() => {
    const onResize = () => setHeight(compute());
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);
  return height;
}

export function MapPage() {
  const { t, f } = useI18n();
  const navigate = useNavigate();
  const params = useParams();
  const runs = useRuns();
  const destinations = useDestinations();
  const { runId: lastRunId, setRunId } = useUi();
  // The remembered run is used only while it still exists (it may have been deleted or the demo reset).
  const rememberedRun = runs.data?.some((r) => r.run_id === lastRunId) ? lastRunId : null;
  const runId = params.runId ?? rememberedRun ?? runs.data?.[0]?.run_id ?? null;
  const run = useRun(runId);
  const [selected, setSelected] = useState<string | null>(null);
  const mapHeight = useMapHeight();

  const detail = run.data?.status === 'done' ? run.data : null;
  const timelines = useMemo(
    () => (detail && destinations.data ? buildTimelines(detail.routes, detail.stops, destinations.data) : []),
    [detail, destinations.data],
  );

  const schematic = detail?.distance_source?.provider === 'osrm';
  const roads = useRoadTimelines(timelines, !schematic);

  if (runs.isLoading) return <Spinner label={t('common.loading')} />;
  // A failed load is not the same as "no runs yet": say so instead of showing the empty state.
  if (runs.isError)
    return (
      <>
        <PageHeader title={t('map.title')} />
        <Notice tone="danger">{t('common.error')}</Notice>
      </>
    );
  if (!runId) {
    return (
      <>
        <PageHeader title={t('map.title')} />
        <Card>
          <Empty
            action={
              <ButtonLink to="/optimizacion" variant="primary">
                {t('res.goOptimize')}
              </ButtonLink>
            }
          >
            {t('res.noRuns')}
          </Empty>
        </Card>
      </>
    );
  }

  const selectedTruck = detail?.routes.find((r) => r.route_id === selected)?.truck_number;

  return (
    <>
      <PageHeader
        title={t('map.title')}
        subtitle={
          detail
            ? `${detail.scenario_name} · ${t(`algo.${detail.run.algorithm}`)} · ${f.int(detail.run.n_trucks)} ${t('unit.trucks')} · ${f.km(detail.run.total_km)}`
            : undefined
        }
        actions={
          <>
            {/* Level with the run selector, not stretched to the height of its label. */}
            {selectedTruck != null && (
              <span className="flex h-11 items-center">
                <Badge tone="accent">{t('res.selected', { n: selectedTruck })}</Badge>
              </span>
            )}
            <Field label={t('res.run')} htmlFor="map-run">
              <Select
                id="map-run"
                value={runId}
                onChange={(e) => {
                  setRunId(e.target.value);
                  setSelected(null);
                  navigate(`/mapa/${e.target.value}`);
                }}
                className="min-w-64"
              >
                {runs.data?.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.run_id} · {t(`algo.${r.algorithm}`)} · {r.n_trucks} {t('unit.trucks')}
                  </option>
                ))}
              </Select>
            </Field>
            <ButtonLink to={`/resultados/${runId}`} icon={<BarChart3 className="size-4" />}>
              {t('map.toResults')}
            </ButtonLink>
          </>
        }
      />
      {run.isError ? (
        <Notice tone="danger">{t('common.error')}</Notice>
      ) : !detail || !destinations.data ? (
        <Spinner label={t('common.loading')} />
      ) : (
        <div className="flex flex-col gap-3">
          {timelines.length > 0 && (
            <Notice tone="info">{t(schematic ? 'map.osrmSchematic' : 'map.illustrative')}</Notice>
          )}
          {!schematic && roads.ready + roads.failed.size < roads.total && (
            <Notice tone="info">{t('map.roadsLoading', { done: roads.ready, total: roads.total })}</Notice>
          )}
          {!schematic && roads.failed.size > 0 && (
            <Notice tone="warn">
              <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                {t('map.roadsFailed', { n: roads.failed.size })}
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<RotateCcw className="size-3.5" />}
                  onClick={roads.retry}
                >
                  {t('map.roadsRetry')}
                </Button>
              </span>
            </Notice>
          )}
          <Simulator
            key={detail.run.run_id}
            timelines={roads.timelines}
            failed={schematic ? new Set(timelines.map(({ route }) => route.route_id)) : roads.failed}
            destinations={destinations.data}
            selected={selected}
            onSelect={setSelected}
            mapHeight={mapHeight}
          />
        </div>
      )}
    </>
  );
}
