// Identidade visual "azul médico" do HealthOS (SPEC/2026-11-27-identidade-visual-azul-medico.md).
// Script clássico carregado logo depois do Tailwind (CDN) em todas as páginas: reconfigura as escalas
// de cor usadas pelas classes das páginas, para que a mesma identidade valha em todo o sistema sem
// mexer na lógica de nenhuma página. Só aparência: nada aqui decide acesso.
(function () {
    // Azul médico (#1479B8 = 600; branco sobre ele: 4,7:1) até o azul profundo (#183B56 = 900).
    const blue = {
        50: '#EEF6FC', 100: '#D9EBF7', 200: '#B3D6EF', 300: '#80BBE2', 400: '#4C9DD2', 500: '#2589C7',
        600: '#1479B8', 700: '#10629A', 800: '#0F4F7C', 900: '#183B56', 950: '#0F2A3F',
    };
    // Neutros azulados: fundo suave (#F3F7FA = 50), bordas (#E1EAF0 = 200), texto principal (#263746 = 800).
    const neutral = {
        50: '#F3F7FA', 100: '#EAF1F6', 200: '#E1EAF0', 300: '#C7D5E0', 400: '#8DA0B1', 500: '#5A6E80',
        600: '#475B6C', 700: '#36495A', 800: '#263746', 900: '#183B56', 950: '#0F2537',
    };
    // Verde saúde (#16A085 = 500). Botões e textos usam 600/700, que passam 4,5:1 com o branco.
    const green = {
        50: '#E8F8F4', 100: '#C8EEE4', 200: '#96DDCB', 300: '#5CC6AD', 400: '#2FB295', 500: '#16A085',
        600: '#11806A', 700: '#0E6B59', 800: '#0C5848', 900: '#0A473B', 950: '#052A23',
    };
    window.tailwind = window.tailwind || {};
    window.tailwind.config = {
        theme: {
            extend: {
                colors: {
                    blue, sky: blue, slate: neutral, gray: neutral, green, emerald: green, teal: green,
                    hos: { primary: '#1479B8', health: '#16A085', deep: '#183B56', surface: '#F3F7FA',
                           text: '#263746', border: '#E1EAF0' },
                },
                fontFamily: { sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'] },
                // Cantos discretamente arredondados (cards e modais).
                borderRadius: { xl: '0.625rem', '2xl': '0.875rem', '3xl': '1.125rem' },
            },
        },
    };
}());
