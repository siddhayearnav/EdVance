import { PageHeader } from "@/components/common";
import { AnalyticsDashboard } from "@/components/shared/analytics-dashboard";
export default function Page() {
  return (<><PageHeader title="Analytics" description="All figures are computed live from the application database." /><AnalyticsDashboard /></>);
}
