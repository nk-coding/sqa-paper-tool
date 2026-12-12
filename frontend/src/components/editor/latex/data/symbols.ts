/** Math symbols of the symbol palette: the command, a Unicode glyph for the button, an optional snippet. */

export interface MathSymbol {
    cmd: string;
    glyph: string;
    /** Snippet template (`${}` fields) for commands with arguments. */
    snippet?: string;
}

export interface SymbolGroup {
    id: "greek" | "operators" | "relations" | "arrows" | "misc";
    symbols: MathSymbol[];
}

const list = (pairs: string): MathSymbol[] =>
    pairs.trim().split(/\s+/).map((p) => {
        const [cmd, glyph] = p.split("=");
        return { cmd: `\\${cmd}`, glyph };
    });

export const SYMBOL_GROUPS: SymbolGroup[] = [
    {
        id: "greek",
        symbols: list(`alpha=α beta=β gamma=γ delta=δ epsilon=ϵ varepsilon=ε zeta=ζ eta=η theta=θ vartheta=ϑ iota=ι
            kappa=κ lambda=λ mu=μ nu=ν xi=ξ pi=π rho=ρ sigma=σ tau=τ upsilon=υ phi=ϕ varphi=φ chi=χ psi=ψ omega=ω
            Gamma=Γ Delta=Δ Theta=Θ Lambda=Λ Xi=Ξ Pi=Π Sigma=Σ Upsilon=Υ Phi=Φ Psi=Ψ Omega=Ω`),
    },
    {
        id: "operators",
        symbols: [
            { cmd: "\\frac", glyph: "a⁄b", snippet: "\\frac{${}}{${}}" },
            { cmd: "\\sqrt", glyph: "√x", snippet: "\\sqrt{${}}" },
            { cmd: "^", glyph: "xⁿ", snippet: "^{${}}" },
            { cmd: "_", glyph: "xₙ", snippet: "_{${}}" },
            ...list(`sum=∑ prod=∏ int=∫ oint=∮ partial=∂ nabla=∇ pm=± mp=∓ times=× div=÷ cdot=⋅ ast=∗ circ=∘ bullet=∙
                oplus=⊕ otimes=⊗ cap=∩ cup=∪ wedge=∧ vee=∨ setminus=∖`),
        ],
    },
    {
        id: "relations",
        symbols: list(`leq=≤ geq=≥ neq=≠ approx=≈ equiv=≡ sim=∼ simeq=≃ cong=≅ propto=∝ ll=≪ gg=≫ subset=⊂ subseteq=⊆
            supset=⊃ supseteq=⊇ in=∈ notin=∉ ni=∋ perp=⊥ mid=∣ parallel=∥ models=⊨ vdash=⊢`),
    },
    {
        id: "arrows",
        symbols: list(`to=→ leftarrow=← leftrightarrow=↔ Rightarrow=⇒ Leftarrow=⇐ Leftrightarrow=⇔ mapsto=↦
            longrightarrow=⟶ implies=⟹ iff=⟺ uparrow=↑ downarrow=↓ nearrow=↗ searrow=↘ hookrightarrow=↪`),
    },
    {
        id: "misc",
        symbols: [
            ...list(`infty=∞ forall=∀ exists=∃ nexists=∄ emptyset=∅ neg=¬ ldots=… cdots=⋯ vdots=⋮ ddots=⋱ ell=ℓ hbar=ℏ
                Re=ℜ Im=ℑ aleph=ℵ angle=∠ triangle=△ prime=′ top=⊤ bot=⊥`),
            { cmd: "\\mathbb", glyph: "ℝ", snippet: "\\mathbb{${R}}" },
            { cmd: "\\mathcal", glyph: "𝒜", snippet: "\\mathcal{${A}}" },
            { cmd: "\\hat", glyph: "x̂", snippet: "\\hat{${}}" },
            { cmd: "\\bar", glyph: "x̄", snippet: "\\bar{${}}" },
            { cmd: "\\vec", glyph: "x⃗", snippet: "\\vec{${}}" },
        ],
    },
];
