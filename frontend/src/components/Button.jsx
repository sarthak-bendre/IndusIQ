const STYLES = {
  primary: 'bg-layout px-5 py-2.5 font-semibold text-white hover:bg-layout-deep',
  secondary: 'border border-ink-soft px-5 py-2.5 font-semibold hover:border-ink hover:bg-white',
  text: 'text-link',
};

export default function Button({ look = 'primary', type = 'button', className = '', ...props }) {
  return (
    <button
      type={type}
      className={`cursor-pointer rounded-sm disabled:cursor-default disabled:opacity-50 ${STYLES[look]} ${className}`}
      {...props}
    />
  );
}
