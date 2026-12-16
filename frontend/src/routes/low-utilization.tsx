import { createFileRoute } from '@tanstack/react-router';
import { AppShell } from '@/components/cloud/AppShell';
import { UtilizationView } from '@/components/cloud/Views';
export const Route = createFileRoute('/low-utilization')({ head:()=>({meta:[{title:'Resource use | Cloud Advisor'},{name:'description',content:'See how much CPU and memory your cloud resources use.'},{property:'og:title',content:'Resource use | Cloud Advisor'},{property:'og:description',content:'See how much CPU and memory your cloud resources use.'},{property:'og:type',content:'website'},{name:'twitter:card',content:'summary_large_image'}]}),component:()=> <AppShell><UtilizationView/></AppShell> });
