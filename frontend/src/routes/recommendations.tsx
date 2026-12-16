import { createFileRoute } from '@tanstack/react-router';
import { AppShell } from '@/components/cloud/AppShell';
import { RecommendationsView } from '@/components/cloud/Views';
export const Route = createFileRoute('/recommendations')({ head:()=>({meta:[{title:'Recommendations | Cloud Advisor'},{name:'description',content:'Review cloud recommendations to lower your costs.'},{property:'og:title',content:'Recommendations | Cloud Advisor'},{property:'og:description',content:'Review cloud recommendations to lower your costs.'},{property:'og:type',content:'website'},{name:'twitter:card',content:'summary_large_image'}]}),component:()=> <AppShell><RecommendationsView/></AppShell> });
