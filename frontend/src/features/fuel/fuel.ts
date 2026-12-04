/**
 * Fuel names and the cost per km of the fleet. The ministry names fuels in Spanish ("Gasoleo A"); known ones
 * get a proper name in each language, unknown ones keep the ministry's name.
 */
import type { FuelPriceStatus } from '@/types/api';

const NAMES: Record<string, { es: string; en: string }> = {
  gasoleo_a: { es: 'Gasóleo A', en: 'Diesel' },
  gasoleo_premium: { es: 'Gasóleo Premium', en: 'Premium diesel' },
  gasoleo_b: { es: 'Gasóleo B (agrícola)', en: 'Diesel B (agricultural)' },
  gasolina_95_e5: { es: 'Gasolina 95 E5', en: 'Petrol 95 E5' },
  gasolina_95_e10: { es: 'Gasolina 95 E10', en: 'Petrol 95 E10' },
  gasolina_95_e5_premium: { es: 'Gasolina 95 E5 Premium', en: 'Petrol 95 E5 Premium' },
  gasolina_98_e5: { es: 'Gasolina 98 E5', en: 'Petrol 98 E5' },
  gasolina_98_e10: { es: 'Gasolina 98 E10', en: 'Petrol 98 E10' },
  gases_licuados_del_petroleo: { es: 'GLP (autogás)', en: 'LPG (autogas)' },
  gas_natural_comprimido: { es: 'Gas natural comprimido (GNC)', en: 'Compressed natural gas (CNG)' },
  gas_natural_licuado: { es: 'Gas natural licuado (GNL)', en: 'Liquefied natural gas (LNG)' },
  biodiesel: { es: 'Biodiésel', en: 'Biodiesel' },
  bioetanol: { es: 'Bioetanol', en: 'Bioethanol' },
  hidrogeno: { es: 'Hidrógeno', en: 'Hydrogen' },
  adblue: { es: 'AdBlue', en: 'AdBlue' },
  diesel_renovable: { es: 'Diésel renovable', en: 'Renewable diesel' },
};

export function fuelName(code: string, name: string, language: 'es' | 'en'): string {
  return NAMES[code]?.[language] ?? name;
}

/** EUR per km of a truck: litres per km times the price of a litre. */
export const costPerKm = (litresPer100Km: number, eurPerLitre: number) => (litresPer100Km / 100) * eurPerLitre;

export const STATUS_TONE: Record<FuelPriceStatus, 'ok' | 'warn' | 'neutral'> = {
  live: 'ok',
  stale: 'warn',
  reference: 'neutral',
};
