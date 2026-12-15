"use client";
import dynamic from "next/dynamic";

const PropertyMap = dynamic(() => import("./PropertyMap"), { ssr: false, loading: () => <div className="h-[360px] animate-pulse rounded-xl bg-slate-100" /> });
export default PropertyMap;
