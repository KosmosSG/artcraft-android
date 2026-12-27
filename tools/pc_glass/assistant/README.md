# Build 3 · ArtCraft AI Assistant

Use Pc → Show AI Assistant or Window → Show / Hide AI Assistant. Ctrl+Shift+F12 is the new default command. Ctrl+Shift+A remains RAW Develop Filter. Drag the title bar to move the assistant. Clear "Show floating button when closed" and close the panel for a clean canvas. Hiding the open panel through a menu hides its button too. Android stores these visibility settings locally. The panel follows PhotoCraft's Liquid Glass / Standard preference.

Choose an image from Android storage or share a PNG, WebP or JPEG to this test app and use **Use last shared image** after PhotoCraft has opened it. Sharing keeps standard image opening intact. Pick **Place in active document** for a separate embedded layer, or prepare text, attach the image and create a fresh poster. Fill scales to cover, with overflow cropped by the canvas. Uncheck for fit. The imported image stays local and separate from editable text. Limits are 48 MP and 64 MiB. Portrait orientation metadata, fit, saved smart objects, undo, shortcuts and preferences need device testing.

For a no-key poster with Gemini, generate and download the picture in Gemini Chat first. Then use PhotoCraft's prompt for the editable text layout. Chat import cannot execute commands or choose local paths. Direct Gemini AppFunctions control is not enabled.

# Chat workflow · Gemini Chat without an API key

Open AI Assistant → Gemini Chat. Choose the size and enter your brief. Tap Copy prompt & open Gemini. This puts the brief and schema on the system clipboard and opens the Gemini web address. Paste the prompt and send it yourself. Copy the JSON code block, return to PhotoCraft and tap Paste reply. Alternatively share plain text to the test app and tap Load shared text. Sharing a conversation link will not import a layout. If editing JSON by hand, tap Review JSON.

Only the displayed solid fill and up to eight editable text lines can be created. Review the text, then explicitly create a new document. Do not share confidential material. The clipboard can retain your prompt. The no-key mode never calls the provider API. Direct Gemini AppFunctions integration is not enabled.

# PhotoCraft AI Assistant · Android pilot

This overlay is applied after the v0.24.6 Android.2 Glass 16 reconstruction. The release workflow is not used. Install the isolated ARM64 test package alongside stable.

1. Tap AI Assistant near the bottom right. Select Local and 4:5. Enter one line each for the name, headline and invitation. Prepare layout, edit a line in review and create the new document.
2. Check for a 1080 × 1350 document, solid fill and three separately editable type layers. Confirm the original tab is untouched. Check Undo, Save As, reopen and text editing. Try square and story sizes too.
3. In Standard and Liquid Glass modes, check touch, IME, keyboard, Esc, panel close and stylus interaction. Check that empty input and more than eight local lines leave the canvas unchanged.
4. Optional cloud test with your own provider credentials. Choose Gemini, OpenAI or Claude. Confirm the model ID is available on the account. Enter a key for one request. Use a non-sensitive brief such as “An evening jazz poster with three lines: Blue Hour, Saturday, Doors at seven. Navy and gold.” Check the layer summary before creating. API billing may apply. Use a different key per provider.
5. Test a wrong key and no network. No document should be created. Discarding a reply or closing the panel stops local use of the response but cannot retract an already submitted request.

The brief and dimensions are sent directly to the selected HTTPS provider. No arbitrary model commands, existing document data, image uploads, automatic saving, external assistant endpoint or bundled API credentials. The review shows text and placement metadata, not a pixel-accurate proof. Check text fit and font availability in the resulting document. If an engine operation fails mid-creation, the partial new document remains available to inspect or close without saving.
