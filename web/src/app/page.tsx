import { MapLoader } from "@/components/map-loader";

export default function Home() {
  return (
    <main className="flex flex-1 flex-col" style={{ minHeight: "calc(100dvh - 3.5rem)" }}>
      <MapLoader />
    </main>
  );
}
