# PhotoCraft AI Poster · Android pilot

This overlay is applied after the v0.24.6 Android.2 Glass 16 reconstruction. The release workflow is not used. Install the isolated ARM64 test package alongside stable.

1. Tap AI Poster near the bottom right. Select Local and 4:5. Enter one line each for the name, headline and invitation. Prepare layout, edit a line in review and create the new document.
2. Check for a 1080 × 1350 document, solid fill and three separately editable type layers. Confirm the original tab is untouched. Check Undo, Save As, reopen and text editing. Try square and story sizes too.
3. In Standard and Liquid Glass modes, check touch, IME, keyboard, Esc, panel close and stylus interaction. Check that empty input and more than eight local lines leave the canvas unchanged.
4. Optional cloud test with your own provider credentials. Choose Gemini, OpenAI or Claude. Confirm the model ID is available on the account. Enter a key for one request. Use a non-sensitive brief such as “An evening jazz poster with three lines: Blue Hour, Saturday, Doors at seven. Navy and gold.” Check the layer summary before creating. API billing may apply. Use a different key per provider.
5. Test a wrong key and no network. No document should be created. Discarding a reply or closing the panel stops local use of the response but cannot retract an already submitted request.

The brief and dimensions are sent directly to the selected HTTPS provider. No arbitrary model commands, existing document data, image uploads, automatic saving, external assistant endpoint or bundled API credentials. The review shows text and placement metadata, not a pixel-accurate proof. Check text fit and font availability in the resulting document. If an engine operation fails mid-creation, the partial new document remains available to inspect or close without saving.
