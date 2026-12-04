'use client';

import { useState, type FormEvent } from 'react';
import { DoorOpen } from 'lucide-react';
import { validCharacterLogin } from '../../lib/character-login.mjs';

export type CharacterCredentials = { username: string; password: string };

export function WebsiteAccountForm({
  onSignIn,
  onCreate,
}: {
  onSignIn: (credentials: CharacterCredentials) => void;
  onCreate: () => void;
}) {
  const [error, setError] = useState('');

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const username = String(fields.get('username') ?? '');
    const password = String(fields.get('password') ?? '');
    if (!validCharacterLogin(username, password)) {
      setError('Enter your Mordor character name and password.');
      return;
    }
    form.reset();
    onSignIn({ username, password });
  }

  return <>
    <p>Use the same character name and password you use in HollowDeep MUD.</p>
    <form className="website-account-form" onSubmit={submit}>
      <label>Character name<input name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} minLength={3} maxLength={19} pattern="[A-Za-z]+" required /></label>
      <label>Password<input name="password" type="password" autoComplete="current-password" minLength={3} maxLength={14} required /></label>
      {error && <p className="website-account-error" role="alert">{error}</p>}
      <div className="website-account-actions">
        <button className="join-button" type="submit"><DoorOpen size={16}/>Sign in and play</button>
        <button className="secondary-button" type="button" onClick={onCreate}>Create a character</button>
      </div>
    </form>
    <p>New characters are created in the game terminal and can also be played in a MUD client.</p>
  </>;
}
