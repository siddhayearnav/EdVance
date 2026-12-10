import { PageHeader } from "@/components/common";
import { ApplicationsTable } from "@/components/manager/applications-table";
export default function Page() {
  return (
    <>
      <PageHeader title="Document verification" description="Your assigned applications. Open one and choose the Documents tab to compare originals with extracted data." />
      <ApplicationsTable fixedAssigned="me" linkSuffix="?tab=documents" emptyText="No applications are assigned to you." />
    </>
  );
}
