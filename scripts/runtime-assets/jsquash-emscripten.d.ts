/// <reference types="emscripten" />

// @jsquash/webp publishes the older EmscriptenWasm namespace in its declarations.
declare namespace EmscriptenWasm {
  type Module = EmscriptenModule;
  type ModuleOpts = EmscriptenModule;
  type ModuleFactory<T extends Module> = EmscriptenModuleFactory<T>;
}
