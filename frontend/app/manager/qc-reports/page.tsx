import { PageHeader } from "@/components/common";
import { ApplicationsTable } from "@/components/manager/applications-table";
export default function Page() {
  return (
    <>
      <PageHeader title="Quality-check reports" description="Filter by QC result and open an application to read its full report." />
      <ApplicationsTable linkSuffix="?tab=qc" />
    </>
  );
}
