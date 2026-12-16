import { createFileRoute } from '@tanstack/react-router';
import { AppShell } from '@/components/cloud/AppShell';
import { UnusedView } from '@/components/cloud/Views';
export const Route = createFileRoute('/unused-services')({ head:()=>({meta:[{title:'Low utilization | Cloud Advisor'},{name:'description',content:'Review cloud services with low utilization and check their monthly cost.'},{property:'og:title',content:'Low utilization | Cloud Advisor'},{property:'og:description',content:'Review cloud services with low utilization and check their monthly cost.'},{property:'og:type',content:'website'},{name:'twitter:card',content:'summary_large_image'}]}),component:()=> <AppShell><UnusedView/></AppShell> });
