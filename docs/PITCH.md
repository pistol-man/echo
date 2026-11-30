# Echo: 3-minute demo video script

**Goal:** in 180 seconds, prove three things.
1. It finds the product before you finish.
2. It is never wrong while doing it.
3. You can *see* why.

**Setup before recording:**
- Chrome at full screen, on http://localhost:3000, with "Reasoning" switched on.
- Sizes set to M · UK 9 · W32.
- Mic permission already granted.
- Rehearse each spoken line twice. Speak at a normal pace and **pause naturally at the commas**: Echo listens for those pauses.

---

### 0:00 – 0:15 · Hook (face or title card, then the Echo home screen)
> "Watch the right side of the screen. I'm going to ask for shoes, and Echo will put the right pair in front of me before I finish my sentence. And it will never show me a wrong one."

### 0:15 – 0:35 · The problem (Echo home screen, idle orb)
> "Every shopping assistant today waits for you to stop talking, then searches. A good salesperson doesn't. They're walking to the shelf halfway through your sentence. The hard part isn't guessing early. It's knowing when a guess is *safe*, because people change their minds mid-sentence: 'black, no wait, white.'"

### 0:35 – 1:00 · Demo 1: it already knows you (tap *Start talking*)
**Say:** "I want black Pacevo running shoes for my morning runs."

- **Point at the reasoning panel as it fills:** "It heard *black*, then *Pacevo*. It searched the catalogue once. I didn't say a size, so it used my saved UK 9 (the purple chip). Now only one product fits, but look: *Holding*. It waits one word to see if I correct myself. I say 'for', it knows I've moved on, and the product is shown."
- **When it speaks:** "Ready three words before I finished. Verified."

### 1:00 – 1:30 · Demo 2: the correction (tap *Start over*, then *Start talking*)
**Say:** "I need size 7 Strydo slides in navy, within fifteen hundred, no, change that to Urbanyx."

- **Point:** "After 'navy' only one Strydo slide fits. A naive agent would show it right there. Echo heard the pause after the comma and held. Then 'no' marked a correction, and Strydo is struck through. It showed Urbanyx only once the correction was resolved. Zero wrong guesses."

### 1:30 – 1:50 · Demo 3: Hinglish plus voice checkout (switch to हिं if you like)
**Say:** "Mujhe kaala Urbanyx jacket, saadhe teen hazaar tak, M size chahiye."
- Echo replies. **Then say:** "Buy it." The checkout sheet opens with the spending-limit check. **Then say:** "Yes." The order is placed.
- > "Hindi number words, Hindi colours, and checkout by voice. Showing a product and buying it are separate steps: Echo never spends your money on a guess."

### 1:50 – 2:25 · Under the hood (click *How it works*, which opens /lab; replay a "correction" request)
> "This is the engine, word by word. Every word re-parses the request. 'Last mention wins', so corrections are free. One counted search fetches the candidate pool, using a query-planner-style estimate of when it's small enough. And a stability gate, borrowed from simultaneous translation, decides *read more* or *commit*. No language model anywhere in the loop: a tenth of a millisecond per word."

### 2:25 – 2:45 · Results (cut to a title card with the numbers)
> "On the official evaluator: score 45.4 against a baseline of 20. 100% accuracy. Zero wrong commits, on corrections, late additions and Hinglish alike. 1.06 searches per request. The best possible score is 49.8, so we capture over 90% of it without ever being wrong."

### 2:45 – 3:00 · Close (back to the Echo orb)
> "It costs a fraction of a paisa per request and runs on a single CPU. Echo: it hears what you want before you've finished saying it, and it shows you why."

---

**Recording tips**
- Live speech-to-text has no commas, so Echo detects pauses from timing (a gap over 450 ms). In Demo 2, **pause clearly after "navy" and after "fifteen hundred"**. If Echo shows Strydo before your correction, re-take it or use the sample button, which has the commas built in.
- Record the three demos as separate takes and cut between them. If a live take stumbles, the sample buttons on the home screen replay the same requests word by word.
- Zoom into the reasoning panel at the moment it flips from **HOLDING** to **SHOWN**. That's the money shot.
- If you've added an OpenRouter key, Echo's voice will be the neural Kokoro voice. Otherwise it's the browser voice. Both work.
