/* eslint-disable @next/next/no-img-element -- product images are external links set by the
   shop admin; next/image would need every host allow-listed in advance. */

export function ProductImage({ src, alt }: { src: string | null; alt: string }) {
  if (!src) {
    return (
      <div className="flex aspect-square w-full items-center justify-center rounded-[10px] bg-fill text-footnote text-label">
        No image
      </div>
    );
  }
  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      referrerPolicy="no-referrer"
      className="aspect-square w-full rounded-[10px] bg-fill object-cover"
    />
  );
}
