"use client";

import {
  BrandVariants,
  createDarkTheme,
  createLightTheme,
  FluentProvider,
} from "@fluentui/react-components";
import { ReactNode, useEffect, useState } from "react";

const parkingBrand: BrandVariants = {
  10: "#031C18", 20: "#07342E", 30: "#0A4A42", 40: "#0B5E54",
  50: "#0D7065", 60: "#0F8175", 70: "#159387", 80: "#20A69A",
  90: "#3BB8AC", 100: "#5BC9BE", 110: "#7DD8CE", 120: "#A1E5DE",
  130: "#BFEDE8", 140: "#D7F4F0", 150: "#EAF9F7", 160: "#F5FCFB",
};

const lightTheme = createLightTheme(parkingBrand);
const darkTheme = createDarkTheme(parkingBrand);

export function Providers({ children }: { children: ReactNode }) {
  const [dark, setDark] = useState(false);

  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const update = () => setDark(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  return <FluentProvider className={`parking-provider ${dark ? "theme-dark" : "theme-light"}`} theme={dark ? darkTheme : lightTheme}>{children}</FluentProvider>;
}
