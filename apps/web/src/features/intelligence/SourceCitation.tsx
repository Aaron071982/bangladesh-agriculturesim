export function SourceCitation({
  datasetSlug,
  licenseName,
  attribution,
  governmentCertified = false,
}: {
  datasetSlug?: string | null;
  licenseName?: string | null;
  attribution?: string | null;
  governmentCertified?: boolean;
}) {
  return (
    <div data-testid="source-citation" className="space-y-1 text-sm text-slate-700">
      {attribution && <p>{attribution}</p>}
      {datasetSlug && (
        <p>
          Dataset <span className="font-mono text-xs">{datasetSlug}</span>
          {licenseName ? ` · ${licenseName}` : ""}
        </p>
      )}
      <p className="text-xs text-slate-600">
        {governmentCertified
          ? "A steward recorded government certification for this dataset."
          : "Not government-certified. Publication for internal display is not official endorsement."}
      </p>
    </div>
  );
}

export function UncertaintyNote({ text }: { text?: string }) {
  return (
    <p data-testid="uncertainty-note" className="text-xs text-slate-600">
      {text ?? "No quantitative uncertainty is attached to administrative identity records."}
    </p>
  );
}

export function UnavailableTranslation({ language }: { language: string }) {
  return (
    <p data-testid="unavailable-translation" className="text-sm text-slate-600">
      A verified {language} name is not available from the source. None has been generated.
    </p>
  );
}
