# Competitive Role Taxonomy

This app should treat roles as soft scores, not one hard label. Smogon starts with four broad teambuilding roles: wallbreaker, setup sweeper, wall, and pivot. Role compendiums then split those into utility, offensive, defensive, weather, and Trick Room buckets. The app uses that as the first working taxonomy.

## Offense

- Physical wallbreaker
- Special wallbreaker
- Mixed wallbreaker
- Physical sweeper
- Special sweeper
- Late-game cleaner
- Revenge killer
- Priority attacker
- Choice item user

## Defense

- Physical wall
- Special wall
- Mixed wall
- Tank
- Status absorber

## Momentum

- Offensive pivot
- Defensive pivot
- VoltTurn pivot

## Hazards

- Stealth Rock setter
- Spikes setter
- Toxic Spikes setter
- Sticky Web setter
- Hazard removal
- Anti-lead
- Spinblocker or hazard prevention

## Utility

- Speed control
- Status spreader
- Knock Off / item removal
- Stallbreaker
- Phazer
- Screens setter
- Cleric
- Wish support
- Trapper

## Field Control

- Trick Room setter
- Weather setter
- Terrain setter

## Doubles / VGC

- Fake Out support
- Redirection support
- Tailwind support
- Trick Room support
- Wide Guard / Quick Guard support
- Helping Hand / Coaching support

## Current Feature Signals

The current implementation can score these directly from Smogon move/item usage:

- Entry hazards: Stealth Rock, Spikes, Toxic Spikes, Sticky Web, Stone Axe
- Removal: Rapid Spin, Defog, Mortal Spin, Tidy Up, Court Change
- Pivoting: U-turn, Volt Switch, Flip Turn, Parting Shot, Teleport, Chilly Reception
- Recovery and cleric moves
- Setup moves
- Speed control, priority, status spreading, phazing, screens
- Trick Room, weather, terrain, item removal, trapping, Fake Out, redirection, doubles support

Some roles still need better learned signals:

- Choice item user should use item archetypes, not just moves.
- Spinblocker / hazard prevention needs abilities and Ghost typing.
- Anti-lead needs lead-position data from replays.
- Wallbreaker quality needs damage-pressure features, not only base stats.
- VGC support needs format-specific training data.

## Sources

- Smogon "Getting Started with Competitive Battling": broad roles and team archetypes.
- Smogon SV OU Role Compendium: utility, offensive, defensive, hazard, weather, and Trick Room buckets.
- Smogon Strategy Dex examples: individual Pokemon often carry multiple role labels such as offensive hazard setter, mixed wallbreaker, screens setter, and special wallbreaker.
