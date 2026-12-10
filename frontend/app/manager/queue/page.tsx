import { PageHeader } from "@/components/common";
import { ApplicationsTable } from "@/components/manager/applications-table";
export default function Page() {
  return (
    <>
      <PageHeader title="Manual review queue" description="Applications whose quality check needs human verification (QC REVIEW)." />
      <ApplicationsTable fixedStatus="MANUAL_REVIEW" emptyText="The manual review queue is empty." />
    </>
  );
}
