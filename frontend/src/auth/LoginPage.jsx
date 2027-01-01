import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { Link, Navigate, useLocation } from 'react-router';
import { z } from 'zod';

import Button from '../components/Button.jsx';
import ErrorMessage from '../components/ErrorMessage.jsx';
import FormField from '../components/FormField.jsx';
import { useAuth } from './authContext.js';
import PumpDrawing from './PumpDrawing.jsx';

const schema = z.object({
  email: z.string().trim().min(1, 'Enter your email'),
  password: z.string().min(1, 'Enter your password'),
});

export default function LoginPage() {
  const { user, logIn } = useAuth();
  const location = useLocation();
  const {
    register,
    handleSubmit,
    setError,
    resetField,
    watch,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(schema), defaultValues: { email: '', password: '' } });

  if (user) return <Navigate to={location.state?.from ?? '/'} replace />;

  async function submit(values) {
    try {
      await logIn(values);
    } catch (error) {
      resetField('password');
      const message = error.code === 'validation_error' ? 'Enter a valid email address.' : error.message;
      setError('root', { message });
    }
  }

  const [email, password] = watch(['email', 'password']);

  return (
    <div className="relative flex min-h-dvh flex-col overflow-hidden bg-layout text-white lg:flex-row lg:justify-between lg:p-8">
      <div aria-hidden="true" className="absolute inset-8 hidden border border-scribe/40 lg:block" />
      <PumpDrawing
        isOrdered={Boolean(email)}
        isBuilt={Boolean(email && password)}
        className="order-1 h-52 w-full translate-x-7 md:h-80 lg:absolute lg:inset-0 lg:h-full lg:translate-x-0"
      />
      <div className="relative px-4 pt-4 lg:max-w-2xl lg:p-10">
        <p className="wide-heading text-xl lg:text-2xl">IndusIQ</p>
        {/* Grows with the window like the drawing, so the two never meet. */}
        <p className="wide-heading mt-3 text-2xl lg:mt-[4vh] lg:text-[clamp(1.75rem,min(3.4vw,5.4vh),5rem)] lg:leading-none">
          Every part in place before production starts
        </p>
        <p className="mt-[2vh] hidden max-w-[22em] text-[clamp(1rem,min(1.25vw,2vh),1.75rem)] text-scribe lg:block">
          IndusIQ shows what is short, who can supply it and when it arrives.
        </p>
      </div>
      <main className="relative order-2 flex-1 bg-floor px-4 py-8 text-ink lg:w-96 lg:flex-none lg:self-end lg:p-8 xl:w-md xl:p-10">
        <form onSubmit={handleSubmit(submit)} noValidate className="mx-auto max-w-sm space-y-5">
          <h1 className="wide-heading text-3xl">Sign in</h1>
          <ErrorMessage>{errors.root?.message}</ErrorMessage>
          <FormField
            label="Email"
            type="email"
            autoComplete="username"
            error={errors.email}
            {...register('email')}
          />
          <FormField
            label="Password"
            type="password"
            autoComplete="current-password"
            error={errors.password}
            {...register('password')}
          />
          <Button type="submit" className="w-full" disabled={isSubmitting || user === undefined}>
            {isSubmitting ? 'Signing in' : 'Sign in'}
          </Button>
          <p className="border-t border-steel pt-5 text-ink-soft">
            Accounts are created by an administrator. If signing in fails for everyone, check the{' '}
            <Link to="/status" className="text-link">
              system status
            </Link>
            .
          </p>
        </form>
      </main>
    </div>
  );
}
