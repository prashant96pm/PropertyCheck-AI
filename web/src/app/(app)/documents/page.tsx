"use client";
import DocumentUploader from "@/components/DocumentUploader";
import { PageHeader } from "@/components/ui";

export default function DocumentsPage() {
  return (
    <>
      <PageHeader title="Document intelligence" subtitle="Extract parties, survey and registration numbers, amounts and dates from property documents, and flag mismatches." />
      <DocumentUploader />
    </>
  );
}
