import { createFileRoute } from '@tanstack/react-router';
import { AppShell } from '@/components/cloud/AppShell';
import { AiRecommendationsView } from '@/components/cloud/Views';

export const Route = createFileRoute('/ai-recommendations')({
  head: () => ({
    meta: [
      { title: 'AI recommendations | Cloud Advisor' },
      { name: 'description', content: 'Review AI recommendations for cloud resources.' },
      { property: 'og:title', content: 'AI recommendations | Cloud Advisor' },
      { property: 'og:description', content: 'Review AI recommendations for cloud resources.' },
      { property: 'og:type', content: 'website' },
      { name: 'twitter:card', content: 'summary_large_image' }
    ]
  }),
  component: () => (
    <AppShell>
      <AiRecommendationsView />
    </AppShell>
  )
});
