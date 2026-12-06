# How SafeShift calculates heat stress (WBGT)

## What WBGT is

The **wet bulb globe temperature** is the heat-stress index used by Qatar's law, by
OSHA, by the military and by sports bodies. Air temperature alone misses two things
that decide how hard heat hits a working body:

- **Sun and hot surfaces** (radiant heat). Measured with a black copper globe in the sun.
- **Humidity and wind**, which decide whether sweat can evaporate and cool you.
  Measured with a wet wick around a thermometer, left open to the wind and sun.

WBGT combines three thermometer readings:

```
WBGT = 0.7 x natural wet bulb  +  0.2 x black globe  +  0.1 x air temperature
```

The wet bulb has the largest weight (70%) because, in heat, the body's main way to cool
down is sweating, and humidity is what stops sweat evaporating. That is why a humid
38 °C morning can be more dangerous than a dry 45 °C afternoon.

Qatar's rule: work must stop when WBGT is above **32.1 °C**.

## The problem: nobody measures the globe or the wet wick

Weather models give air temperature, humidity, wind and sunshine, but not the globe or
wet-bulb readings. So they have to be calculated.

## The method: Liljegren et al. (2008)

SafeShift uses the model by Liljegren and colleagues at Argonne National Laboratory,
the method recommended in comparison studies and used by OSHA's WBGT calculator. It
treats each instrument as a small physics problem:

1. **Where is the sun?** From the date, time and coordinates, an astronomy formula gives
   the sun's height in the sky. A low sun hits the side of the globe; a high sun hits
   its top.
2. **How much sunlight is direct and how much is scattered?** Estimated from how the
   measured sunshine compares with the maximum possible at that sun angle.
3. **Wind at the instrument's height.** Weather models give wind at 10 m; instruments
   sit at 2 m, where it is slower. The reduction depends on how stable the air is
   (sunny afternoons mix the air; calm nights do not), using standard EPA tables.
4. **Globe temperature: a heat balance.** The globe heats up from sunlight and warm
   surroundings and loses heat to the air (faster when windy). Its temperature is where
   heat in equals heat out.
5. **Wet-bulb temperature: a heat and evaporation balance.** The wick gains heat from
   air and sun, and loses heat by evaporation (faster when the air is dry and windy).
6. Steps 4 and 5 can't be solved in one go, because the answer appears on both sides
   of the equation. The code guesses, improves the guess, and repeats until it changes
   by less than 0.02 °C (usually 20-60 rounds).

The code (`backend/src/safeshift/wbgt.py`) processes whole arrays at once with NumPy:
a full year for all of Qatar (2.3 million hours) takes about 20 seconds.

## How we know it is right

OSHA's online calculator runs the same algorithm. Its calculation function was called
on **608 test cases** (600 random conditions across Qatar's range of seasons, times,
heat, humidity and wind, plus 8 hand-picked edge cases) and its answers saved in
`backend/tests/data/wbgt_osha_reference.csv`. SafeShift's results match OSHA's to within
**0.001 °C** in every case, for both OSHA's settings and SafeShift's. This runs in CI
on every push.

Further tests check physics that must always hold: sun raises WBGT, wind cools the
globe, humidity raises WBGT, the sun is where astronomy says it is at Doha's noon on
both solstices.

## One deliberate change: minimum wind of 0.5 m/s

Running the model on a year of real data showed that **every extreme value came from
hours where the weather model reported almost no wind** (0.0-0.2 m/s at midday). At
those speeds the original model's 0.13 m/s floor lets the globe reach 70-76 °C, giving
WBGT values up to 44.5 °C and even false alarms in December and February.

A perfectly still day is rare in reality, and workers moving around feel at least some
air flow. Published practice is to raise the floor: Spangler et al. (2022, *Scientific
Data*) use 0.5 m/s, and Lemke & Kjellstrom (2012) suggest 1 m/s for workers. SafeShift
uses 0.5 m/s, the more cautious of the two (lower wind means higher WBGT).

Effect on the 2026 data: the yearly maximum fell from 44.5 to 40.2 °C and the winter
false alarms disappeared, while the number of hours above 32.1 °C barely changed
(August: 39,331 to 39,300 point-hours). The floor removes exaggerated peaks, not
genuine danger.

## What the year of data shows

Share of all hourly values across Qatar's 131 grid points above 32.1 °C
(reanalysis weather, December 2025 to November 2026):

| Month | Hours above 32.1 °C |
| --- | --- |
| Dec-Feb | 0% |
| Mar-Apr | under 0.1% |
| May | 1.0% |
| Jun | 5.0% |
| Jul | 18.1% |
| Aug | 40.3% |
| Sep | 23.8% |
| Oct | 13.4% |
| Nov | 0.4% |

These are model estimates, not measurements. September and October still have many
dangerous hours, after the midday ban ends on 15 September, which is the kind of gap a
forecast can help with.

## Limits

- **A forecast is not a legal measurement.** The law expects WBGT measured at the site.
  SafeShift is a planning tool.
- **Grid points are about 11 km apart**, so a site's exact conditions (asphalt, shade,
  buildings, sea breeze) can differ.
- **Model wind and sunshine have errors**; week 6 measures how large they are against
  real airport observations.
- **No adjustment for clothing or workload.** Heavy work and protective clothing make the
  same WBGT more dangerous.

## Reference

Liljegren, J. C., Carhart, R. A., Lawday, P., Tschopp, S., & Sharp, R. (2008). Modeling
the wet bulb globe temperature using standard meteorological measurements. *Journal of
Occupational and Environmental Hygiene*, 5(10), 645-655.

This product includes software produced by UChicago Argonne, LLC under Contract
No. DE-AC02-06CH11357 with the Department of Energy.
