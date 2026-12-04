/** Crew brand mark, app icon, and wordmark components (strict monochrome triad). */

import crewAppIconSvg from "../../assets/brand/crew-app-icon.svg";
import crewMarkSvg from "../../assets/brand/crew-mark.svg";

export function renderCrewMark(size = 24): string {
  return `<span class="crew-mark" style="width:${size}px;height:${size}px;" aria-hidden="true">${crewMarkSvg}</span>`;
}

export function renderCrewAppIcon(size = 28): string {
  return `<span class="crew-app-icon" style="width:${size}px;height:${size}px;" aria-hidden="true">${crewAppIconSvg}</span>`;
}

export function renderCrewBrandLockup(iconSize = 28): string {
  return `
    <span class="crew-lockup">
      ${renderCrewAppIcon(iconSize)}
      <span class="crew-wordmark">Crew</span>
    </span>
  `;
}
