/**
 * With the real API (VITE_USE_MOCKS=false): one notice at the top of every screen when the backend cannot be
 * reached, or when it answers with data that does not follow the contract (services/api/schemas.ts), with a
 * button to try again. Without it, an unreachable backend would look like an empty application.
 */
import { useSyncExternalStore } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { RotateCcw } from 'lucide-react';
import { Button, Notice } from '@/components/ui';
import { useI18n } from '@/i18n';
import { ApiError, USE_MOCKS } from '@/services';

const API_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '');

type Problem = { kind: 'offline' } | { kind: 'contract'; detail: string } | null;

export function BackendStatus() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const cache = queryClient.getQueryCache();
  // A stable string snapshot, so the notice only re-renders when the problem changes.
  const snapshot = useSyncExternalStore(
    (notify) => cache.subscribe(notify),
    () => {
      for (const query of cache.getAll()) {
        const error = query.state.status === 'error' ? query.state.error : null;
        if (!(error instanceof ApiError)) continue;
        if (error.status === 0) return JSON.stringify({ kind: 'offline' });
        if (error.status === 502 && error.message.startsWith('contract:'))
          return JSON.stringify({ kind: 'contract', detail: error.message.slice('contract:'.length).trim() });
      }
      return 'null';
    },
  );
  const problem = JSON.parse(snapshot) as Problem;
  if (USE_MOCKS || !problem) return null;
  return (
    <div className="mb-4">
      <Notice tone="danger">
        <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {problem.kind === 'offline'
            ? t('backend.offline', { url: API_URL })
            : t('backend.contract', { detail: problem.detail })}
          <Button
            size="sm"
            variant="ghost"
            icon={<RotateCcw className="size-3.5" />}
            onClick={() => void queryClient.refetchQueries({ predicate: (q) => q.state.status === 'error' })}
          >
            {t('common.retry')}
          </Button>
        </span>
      </Notice>
    </div>
  );
}
