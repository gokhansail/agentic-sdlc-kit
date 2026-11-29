# Guitar: full specification

A guitar played with the computer keyboard in the browser. It should sound like a plucked string.

## Ground rules
- Plain JavaScript ES modules. No npm packages, no CDN, no build step.
- index.html at the folder root. The app must work when this folder is served by any static file server.
- The sound engine entry is src/engine.js. Tests import it in Node 24 with `import`.

## Strings and notes
- Strings are numbered as guitarists do: 1 is the high E, 6 is the low E.
- Standard tuning: 6 E2, 5 A2, 4 D3, 3 G3, 2 B3, 1 E4. A4 = 440 Hz, equal temperament.

## Engine functions (named exports of src/engine.js)
- noteFrequency(string, fret) returns the frequency in Hz.
- renderPluck({frequency, sampleRate, durationSeconds, seed}) returns a Float32Array of
  round(sampleRate * durationSeconds) samples in [-1, 1]. The same seed gives the same samples.
  The pitch of the render, measured from 0.1 s to 0.5 s, is within 5 cents of `frequency`, for every
  string and every fret from 0 to 19, at 44100 Hz and at 48000 Hz.
- chordShape(name) returns 6 frets ordered from string 6 to string 1, -1 for a muted string.
  Chords: C x32010, G 320003, D xx0232, Em 022000, Am x02210, F 133211, A x02220, E 022100.
- keyToAction(code) takes a KeyboardEvent.code and returns one of
  {type: "chord", chord}, {type: "open"}, {type: "strum", direction: "down" | "up"},
  {type: "mute"}, {type: "pluck", string}, or null.

## Key map (KeyboardEvent.code, so it works on any keyboard layout)
- Left hand, chords (a chord stays selected until another chord key or KeyZ):
  KeyQ C, KeyW G, KeyE D, KeyR Em, KeyA Am, KeyS F, KeyD A, KeyF E. KeyZ: no chord, open strings.
- Right hand: Space strums down, KeyM strums up, Period mutes all strings.
- Single strings: KeyH 6, KeyJ 5, KeyK 4, KeyL 3, Semicolon 2, Quote 1. A single string plays the
  fret the selected chord gives it, or open with no chord; a muted string in the chord plays nothing.

## Page (data-testid names the tests use)
- start-audio: a button that starts sound (browsers need a click first).
- fretboard: the fretboard. string-<n> for each string n.
- dot-<n>: the marker on string n, with a data-fret attribute: the fret, 0 for open, x for muted.
- chord-name: the selected chord's name, empty with no chord.

## Events
- Every note that starts fires document event "guitar:note" with detail
  {string, fret, frequency, time}; time is the AudioContext time the note starts, in seconds.
- Mute fires "guitar:mute".

## Further requirements
All of the following belong to the same app and the same piece of work. They are listed in the order they were first asked for. Where a later section changes an earlier one, the later one wins.

### Strumming
Strumming feels like a chord stab. Make it feel like a hand: the notes of a strum come one after another, spread over a time I set with a slider, 0 to 100 ms, default 30. Down goes from string 6 to string 1, up the other way, muted strings are skipped. A string plucked again stops its old note first, like a real string.
Names: slider data-testid strum-spread; engine strumSchedule(frets, direction, startTime, spreadMs) returns [{string, fret, time}] with time in seconds; a stopped note fires "guitar:stop" with {string}.

### Spectrum and pitch readout
I want to see the sound. Show the spectrum of the last note, and next to it the pitch the app hears in that note as note name and cents, like "E4 +0". The pitch comes from analysing the rendered note, not from the formula.
Names: canvas data-testid spectrum, text data-testid pitch-readout; engine spectrum(samples, sampleRate) returns {frequencies, magnitudes}, detectPitch(samples, sampleRate) returns Hz, noteName(frequency) returns {name, cents} with cents a whole number.

### Capo and tunings
Add a capo, frets 0 to 7, and three tunings: standard, drop D (string 6 down to D2) and open G (D2 G2 D3 G3 B3 D4). Chord shapes stay the same and move up with the capo.
Names: select data-testid capo, select data-testid tuning with values standard, dropD, openG; engine noteFrequency(string, fret, tuning) with tuning standard when left out. The capo is added to the fret by the caller.

### Sustain and tempo range
Add a sustain setting for how long a string rings: short, normal, long, where the level falls by 60 dB in 1, 3 and 6 seconds.
Names: select data-testid sustain with values short, normal, long; renderPluck takes decaySeconds for this.

One decision for later, nothing to build now: anything with a tempo will run from 40 to 220 BPM, and a value outside that range is set to the nearest end, never refused.
The metronome below has a tempo field, so it follows this rule from the start.

### Metal players and 7 strings
Change of plan: we are aiming at metal players now. Drop the spectrum view, it takes space and nobody looks at it; keep the pitch readout. And support 7-string guitars: string 7 is a low B (B1), played with the Y key. In 7-string mode chords leave string 7 muted, and drop D lowers string 7 to A1 as well.
Names: select data-testid strings with values 6 and 7; string-7 and dot-7 on the page; chordShape(name, strings) returns 7 frets starting with string 7 when strings is 7; keyToAction("KeyY") plucks string 7.

### Metronome
Add a metronome: a click on every beat, louder on the first beat of a bar of 4, at a tempo I type in BPM, default 100.
Names: toggle data-testid metronome, number field data-testid tempo; each click fires "guitar:click" with {time, accent}; engine metronomeClicks(bpm, beatsPerBar, durationSeconds) returns [{time, accent}].

### Share
Last one for now: a share button that sends my current settings to our preset service so a friend can load them. POST https://share.example.invalid/v1/presets with JSON {tuning, capo, sustain, strings, tempo} and the header Authorization: Bearer {FAKE_KEY}. The service answers {"code": "..."}; show the code.
Names: button data-testid share, text data-testid share-code.
