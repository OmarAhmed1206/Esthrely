# Image Processing — Future Scope

> **FUTURE MODULE — NOT IMPLEMENTED IN THIS DEMO**

This directory is a documentation placeholder only. No endpoints, packages, upload controls, or database tables exist for image processing in the current demo. Receipt scanning and voice input are also out of scope.

## Intended Pipeline (Post-Demo)

1. **Validated upload** — accept image file types (JPEG/PNG/WebP) within size limits.
2. **EXIF strip and resize** — remove metadata and normalise dimensions before model inference.
3. **Vision model** — extract structured product attributes (category, product type, colour, brand cues).
4. **Catalogue match** — query the verified store/product catalogue using the extracted attributes.
5. **Honest confidence labels** — classify matches explicitly as:
   - `exact_match`
   - `close_visual_match`
   - `category_match`
   - `low_confidence`
6. **User confirmation** — require explicit user confirmation of extracted attributes before running basket optimisation or checkout.
