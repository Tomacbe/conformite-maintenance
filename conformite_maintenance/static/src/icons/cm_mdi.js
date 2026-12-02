/** @odoo-module **/
// Copyright 2026 Commune de Rixensart
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

/** Couleur de l'icône selon l'état de conformité (mêmes couleurs que le tableau). */
export const HA_STATE_CLASS = {
    valid: "o_cm_ha_valid",
    soon: "o_cm_ha_soon",
    expired: "o_cm_ha_expired",
    ko: "o_cm_ha_ko",
    missing: "o_cm_ha_missing",
    na: "o_cm_ha_na",
    none: "o_cm_ha_none",
};

export const HA_STATE_LABEL = {
    valid: "Valide",
    soon: "Expire bientôt",
    expired: "Expirée",
    ko: "Non conforme",
    missing: "Manquante",
    na: "Non applicable",
    none: "Aucun contrôle",
};

export function haIconClass(icon, state, size = "md") {
    return `o_cm_ha_icon o_cm_ha_${size} ${HA_STATE_CLASS[state] || "o_cm_ha_neutral"}`;
}

/**
 * Mots français → icônes, pour chercher en français et pour les suggestions
 * (la bibliothèque est en anglais).
 */
export const FR_KEYWORDS = [
    ["extincteur", ["fire-extinguisher"]],
    ["dévidoir ria hydrant borne incendie", ["fire-hydrant", "fire-hose"]],
    ["sprinkler", ["sprinkler", "sprinkler-variant", "sprinkler-fire"]],
    ["détection détecteur fumée incendie", ["smoke-detector-variant", "smoke-detector", "smoke-detector-alert", "fire-alert", "fire"]],
    ["centrale alarme sirène", ["alarm-panel", "alarm-light", "alarm-bell", "bell-ring"]],
    ["intrusion sécurité", ["shield-home", "shield-lock", "cctv", "motion-sensor"]],
    ["caméra vidéo", ["cctv", "video"]],
    ["éclairage secours bloc autonome sortie évacuation", ["exit-run", "exit-to-app", "lightbulb-on", "sign-direction"]],
    ["porte coupe-feu rf", ["door-closed", "door", "door-closed-lock", "door-sliding"]],
    ["accès badge contrôle d'accès serrure clé", ["card-account-details", "badge-account", "lock", "key", "key-chain"]],
    ["ascenseur monte-charge", ["elevator-passenger", "elevator", "escalator"]],
    ["chaudière chauffage", ["water-boiler", "radiator", "fire-circle", "heat-pump", "thermostat"]],
    ["pompe à chaleur", ["heat-pump", "heat-pump-outline"]],
    ["ventilation vmc", ["fan", "air-filter", "hvac"]],
    ["climatisation", ["air-conditioner", "hvac", "snowflake"]],
    ["eau sanitaire boiler", ["water-boiler", "water", "water-pump", "pipe-valve"]],
    ["pompe relevage", ["water-pump", "pump"]],
    ["gaz", ["gas-cylinder", "gas-burner", "meter-gas"]],
    ["électricité tableau électrique", ["flash", "lightning-bolt", "fuse", "electric-switch", "meter-electric", "transmission-tower"]],
    ["groupe électrogène", ["generator-stationary", "engine"]],
    ["photovoltaïque solaire panneau", ["solar-panel", "solar-power"]],
    ["batterie onduleur ups", ["battery", "battery-charging", "car-battery"]],
    ["borne recharge voiture", ["ev-station", "ev-plug-type2"]],
    ["paratonnerre foudre", ["lightning-bolt", "weather-lightning"]],
    ["téléphone ligne", ["phone-classic", "phone", "deskphone"]],
    ["réseau wifi informatique", ["router-wireless", "wifi", "access-point", "server"]],
    ["défibrillateur dea premiers secours", ["heart-flash", "medical-bag", "hospital-box"]],
    ["aire de jeux toboggan balançoire", ["slide", "seesaw", "human-child"]],
    ["portail barrière garage", ["gate", "boom-gate", "garage"]],
    ["fenêtre volet store", ["window-closed", "roller-shade", "blinds"]],
    ["toiture escalier échelle", ["home-roof", "stairs", "ladder"]],
    ["citerne cuve mazout", ["storage-tank", "barrel", "oil"]],
    ["sanitaire toilette douche", ["toilet", "shower", "water"]],
    ["cuisine frigo", ["fridge", "stove", "dishwasher"]],
    ["piscine", ["pool"]],
    ["bâtiment", ["office-building", "home-city", "domain"]],
    ["outil divers", ["tools", "wrench", "cog"]],
];

export const SUGGESTED_ICONS = [...new Set(FR_KEYWORDS.flatMap(([, icons]) => icons))];

let iconsPromise = null;
/** Liste [[nom, mots-clés anglais], …] de toutes les icônes (chargée une fois). */
export function loadIconList() {
    if (!iconsPromise) {
        iconsPromise = fetch("/conformite_maintenance/static/lib/mdi/mdi_icons.json")
            .then((r) => r.json())
            .catch(() => SUGGESTED_ICONS.map((name) => [name, ""]));
    }
    return iconsPromise;
}

function normalize(text) {
    return (text || "")
        .toLowerCase()
        .normalize("NFD")
        .replace(/[̀-ͯ]/g, "");
}

/** Recherche en français (mots-clés) puis dans les noms et mots-clés anglais. */
export function searchIcons(list, query, limit = 160) {
    const q = normalize(query).trim();
    if (!q) {
        return SUGGESTED_ICONS;
    }
    const words = q.split(/\s+/);
    const found = new Set();
    for (const [keywords, icons] of FR_KEYWORDS) {
        const k = normalize(keywords);
        if (words.every((w) => k.includes(w))) {
            icons.forEach((icon) => found.add(icon));
        }
    }
    for (const [name, aliases] of list) {
        if (found.size >= limit) {
            break;
        }
        const hay = `${name} ${aliases}`;
        if (words.every((w) => hay.includes(w))) {
            found.add(name);
        }
    }
    return [...found].slice(0, limit);
}
