/*
 * ESPHome Web Server v2 esp-switch component.
 * Standalone custom-element port of packages/v2/src/esp-switch.ts.
 * The markup, state event contract and switch CSS are taken from the
 * upstream ESPHome component; this page does not load ESPHome's Lit bundle.
 * Upstream: https://github.com/esphome/esphome-webserver/tree/dev/packages/v2/src (MIT; see THIRD_PARTY_NOTICES.md)
 */
const ESP_SWITCH_STYLES = `
  :host {
    font-family: ui-monospace, system-ui, "Helvetica", "Arial Narrow", "Roboto",
      "Oxygen", "Ubuntu", sans-serif;
    color-scheme: light dark;
    --primary-color: #03a9f4;
    transition: all 350ms !important;
  }
  .sw,
  .sw * {
    -webkit-tap-highlight-color: transparent;
    user-select: none;
    cursor: pointer;
  }
  input[type="checkbox"] {
    opacity: 0;
    width: 0;
    height: 0;
  }
  input[type="checkbox"]:checked + .lever {
    background-color: currentColor;
    background-image: linear-gradient(
      0deg,
      rgba(255, 255, 255, 0.5) 0%,
      rgba(255, 255, 255, 0.5) 100%
    );
  }
  input[type="checkbox"]:checked + .lever:before,
  input[type="checkbox"]:checked + .lever:after {
    left: 18px;
  }
  input[type="checkbox"]:checked + .lever:after {
    background-color: currentColor;
  }
  .lever {
    content: "";
    display: inline-block;
    position: relative;
    width: 36px;
    height: 14px;
    background-image: linear-gradient(
      0deg,
      rgba(127, 127, 127, 0.5) 0%,
      rgba(127, 127, 127, 0.5) 100%
    );
    background-color: inherit;
    border-radius: 15px;
    margin-right: 10px;
    transition: background 0.3s ease;
    vertical-align: middle;
    margin: 0 16px;
  }
  .lever:before,
  .lever:after {
    content: "";
    position: absolute;
    display: inline-block;
    width: 20px;
    height: 20px;
    border-radius: 50%;
    left: 0;
    top: -3px;
    transition: left 0.3s ease, background 0.3s ease, box-shadow 0.1s ease,
      transform 0.1s ease;
  }
  .lever:before {
    background-color: currentColor;
    background-image: linear-gradient(
      0deg,
      rgba(255, 255, 255, 0.9) 0%,
      rgba(255, 255, 255, 0.9) 100%
    );
  }
  .lever:after {
    background-color: #f1f1f1;
    box-shadow: 0px 3px 1px -2px rgba(0, 0, 0, 0.2),
      0px 2px 2px 0px rgba(0, 0, 0, 0.14),
      0px 1px 5px 0px rgba(0, 0, 0, 0.12);
  }
  input[type="checkbox"]:checked:not(:disabled) ~ .lever:active::before,
  input[type="checkbox"]:checked:not(:disabled).tabbed:focus
    ~ .lever::before {
    transform: scale(2.4);
    background-color: currentColor;
    background-image: linear-gradient(
      0deg,
      rgba(255, 255, 255, 0.9) 0%,
      rgba(255, 255, 255, 0.9) 100%
    );
  }
  input[type="checkbox"]:not(:disabled) ~ .lever:active:before,
  input[type="checkbox"]:not(:disabled).tabbed:focus ~ .lever::before {
    transform: scale(2.4);
    background-color: rgba(0, 0, 0, 0.08);
  }
  input[type="checkbox"][disabled] + .lever {
    cursor: default;
    background-color: rgba(0, 0, 0, 0.12);
  }
  input[type="checkbox"][disabled] + .lever:after,
  input[type="checkbox"][disabled]:checked + .lever:after {
    background-color: #949494;
  }
`;

class EspSwitch extends HTMLElement {
  static get observedAttributes() {
    return ["state", "stateon", "stateoff", "labelon", "labeloff", "color", "disabled", "locked", "aria-label"];
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._toggle = this._toggle.bind(this);
    this._build();
  }

  get labelOn() { return this.getAttribute("labelon") ?? "On"; }
  set labelOn(value) { this.setAttribute("labelon", String(value)); }
  get labelOff() { return this.getAttribute("labeloff") ?? "Off"; }
  set labelOff(value) { this.setAttribute("labeloff", String(value)); }
  get stateOn() { return this.getAttribute("stateon") ?? "ON"; }
  set stateOn(value) { this.setAttribute("stateon", String(value)); }
  get stateOff() { return this.getAttribute("stateoff") ?? "OFF"; }
  set stateOff(value) { this.setAttribute("stateoff", String(value)); }
  get state() { return this.getAttribute("state") ?? this.stateOff; }
  set state(value) { this.setAttribute("state", String(value)); }
  get color() { return this.getAttribute("color") ?? "currentColor"; }
  set color(value) { this.setAttribute("color", String(value)); }
  get disabled() { return this.hasAttribute("disabled"); }
  set disabled(value) { this.toggleAttribute("disabled", Boolean(value)); }

  connectedCallback() { this._update(); }
  attributeChangedCallback() { this._update(); }

  _build() {
    const style = document.createElement("style");
    style.textContent = ESP_SWITCH_STYLES;
    const wrapper = document.createElement("div");
    wrapper.className = "sw";
    const label = document.createElement("label");
    this._offText = document.createTextNode("");
    this._onText = document.createTextNode("");
    this._input = document.createElement("input");
    this._input.id = "checkbox-lever";
    this._input.type = "checkbox";
    this._input.setAttribute("role", "switch");
    this._input.addEventListener("click", this._toggle);
    this._lever = document.createElement("span");
    this._lever.className = "lever";
    label.append(this._offText, this._input, this._lever, this._onText);
    wrapper.append(label);
    this.shadowRoot.replaceChildren(style, wrapper);
  }

  _isOn() { return this.state === this.stateOn; }

  _update() {
    if (!this._input) return;
    this._offText.data = this.labelOff;
    this._onText.data = this.labelOn;
    this._input.checked = this._isOn();
    this._input.disabled = this.disabled;
    this._input.setAttribute("aria-checked", this._input.checked ? "true" : "false");
    const ariaLabel = this.getAttribute("aria-label");
    if (ariaLabel) this._input.setAttribute("aria-label", ariaLabel);
    else this._input.removeAttribute("aria-label");
    this._lever.style.color = this.color;
  }

  _toggle(event) {
    if (this.disabled || this.hasAttribute("locked")) {
      event.preventDefault();
      return;
    }
    const newState = this._isOn() ? this.stateOff : this.stateOn;
    this.dispatchEvent(new CustomEvent("state", {
      detail: { state: newState, id: this.id },
    }));
  }
}

if (!customElements.get("esp-switch")) customElements.define("esp-switch", EspSwitch);
