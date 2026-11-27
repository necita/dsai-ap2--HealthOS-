// Validações dos formulários públicos (cadastro e redefinição de senha). São só ajuda para quem
// preenche: o backend repete todas e é quem decide (SPEC 2026-11-27).

export const RESERVED_TEST_DOMAINS = ['example.com', 'example.org', 'example.net'];
export const RESERVED_TEST_SUFFIXES = ['.example', '.test'];
export const MIN_PASSWORD = 10;

export const digits = value => String(value || '').replace(/\D/g, '');

/** E-mail fictício de teste: example.com/.org/.net ou domínio terminado em .example ou .test. */
export function isTestEmail(email) {
    const value = String(email || '').trim().toLowerCase();
    if (!/^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$/.test(value)) return false;
    const domain = value.split('@')[1];
    return RESERVED_TEST_DOMAINS.includes(domain)
        || RESERVED_TEST_SUFFIXES.some(suffix => domain.endsWith(suffix) && domain.length > suffix.length);
}

/** CPF com 11 dígitos e dígitos verificadores corretos (não diz se o CPF existe). */
export function isValidCpf(cpf) {
    const d = digits(cpf).split('').map(Number);
    if (d.length !== 11 || new Set(d).size === 1) return false;
    const check = size => {
        const total = d.slice(0, size).reduce((sum, n, i) => sum + n * (size + 1 - i), 0) % 11;
        return total < 2 ? 0 : 11 - total;
    };
    return check(9) === d[9] && check(10) === d[10];
}

/** Telefone com DDD: 10 ou 11 dígitos, DDD sem zero à esquerda. */
export function isValidPhone(phone) {
    const d = digits(phone);
    return (d.length === 10 || d.length === 11) && d[0] !== '0';
}

/** Erros do formulário de cadastro, por campo (vazio quando está tudo certo). */
export function signupErrors(form) {
    const errors = {};
    if (String(form.full_name || '').trim().split(/\s+/).join(' ').length < 3) {
        errors.full_name = 'Informe o nome completo fictício.';
    }
    if (!isTestEmail(form.email)) {
        errors.email = 'Use um e-mail fictício: example.com, example.org, example.net, .example ou .test.';
    }
    if (!isValidCpf(form.cpf)) errors.cpf = 'CPF inválido: confira os dígitos verificadores.';
    if (!isValidPhone(form.phone)) errors.phone = 'Informe DDD e número (10 ou 11 dígitos).';
    if (!['PACIENTE', 'MEDICO'].includes(form.account_type)) errors.account_type = 'Escolha Paciente ou Médico.';
    errors.password = passwordError(form.password, form.email);
    if (!errors.password) delete errors.password;
    if (form.password !== form.password_confirmation) errors.password_confirmation = 'As senhas não conferem.';
    if (!form.fictitious_data) errors.fictitious_data = 'Confirme que todos os dados são fictícios.';
    return errors;
}

/** Regra mínima de senha no navegador (a política completa fica no backend). */
export function passwordError(password, email = '') {
    const value = String(password || '');
    if (value.length < MIN_PASSWORD) return `A senha deve ter pelo menos ${MIN_PASSWORD} caracteres.`;
    const lowered = value.toLowerCase();
    const mail = String(email || '').toLowerCase();
    if (mail && (lowered === mail || lowered === mail.split('@')[0])) return 'A senha não pode ser igual ao e-mail.';
    return '';
}
