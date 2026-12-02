/** Unknown address and unexpected errors, shown inside the app shell so the navigation stays available. */
import { isRouteErrorResponse, useRouteError } from 'react-router';
import { Home, RotateCcw } from 'lucide-react';
import { Button, ButtonLink, Card, PageHeader } from '@/components/ui';
import { useI18n } from '@/i18n';

export function NotFoundPage() {
  const { t } = useI18n();
  return (
    <>
      <PageHeader title={t('notFound.title')} subtitle={t('notFound.text')} />
      <Card>
        <ButtonLink to="/" variant="primary" icon={<Home className="size-4" />}>
          {t('notFound.home')}
        </ButtonLink>
      </Card>
    </>
  );
}

export function RouteErrorPage() {
  const { t } = useI18n();
  const error = useRouteError();
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFoundPage />;
  console.error(error);
  return (
    <>
      <PageHeader title={t('error.title')} subtitle={t('error.text')} />
      <Card>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="primary"
            icon={<RotateCcw className="size-4" />}
            onClick={() => window.location.reload()}
          >
            {t('error.reload')}
          </Button>
          <ButtonLink to="/" icon={<Home className="size-4" />}>
            {t('notFound.home')}
          </ButtonLink>
        </div>
      </Card>
    </>
  );
}
