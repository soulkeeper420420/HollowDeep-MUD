'use client';

import { useState, type FormEvent } from 'react';
import { DoorOpen, UserRoundPlus } from 'lucide-react';
import { browserPath } from '../../lib/browser-path.mjs';
import { validCharacterLogin } from '../../lib/character-login.mjs';

export type CharacterCredentials = { username: string; password: string };

export function WebsiteAccountForm({
  registering, onSwitch,
  onSignIn,
  onCreate,
}: {
  registering: boolean;
  onSwitch: (value: boolean) => void;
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

  return <div className="realm-login">
    <header className="realm-login-banner">
      <img className="realm-login-scene" src={browserPath('/hollowdeep-gate.webp')} alt="" />
      <div className="realm-login-heading">
        <img className="realm-login-crest" src={browserPath('/hollowdeep-crest.webp')} alt="" />
        <h2 id="modal-title">Gates of the Realm</h2>
        <p>HollowDeep MUD</p>
      </div>
    </header>
    <div className="realm-login-content">
      {registering ? <>
        <h3>Character signup</h3>
        <p>Choose an unused name at the MUD’s name prompt. Confirm the new character, then follow the game’s questions. Use a password unique to HollowDeep.</p>
        <button className="join-button realm-login-submit" type="button" onClick={onCreate}><UserRoundPlus size={16}/>Begin registration</button>
        <div className="realm-login-new"><button type="button" className="secondary-button" onClick={() => onSwitch(false)}>Already have a character? Sign in</button></div>
      </> : <>
      <h3>Character login</h3>
      <p>Enter your HollowDeep character name and password. A website account is not required.</p>
      <form className="website-account-form" onSubmit={submit}>
        <label>Character name<input name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} minLength={3} maxLength={19} pattern="[A-Za-z]+" required /></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" minLength={3} maxLength={14} required /></label>
        {error && <p className="website-account-error" role="alert">{error}</p>}
        <button className="join-button realm-login-submit" type="submit"><DoorOpen size={16}/>Sign in and play</button>
      </form>
      <div className="realm-login-new">
        <p>First time in HollowDeep?</p>
        <button className="secondary-button" type="button" onClick={() => onSwitch(true)}><UserRoundPlus size={16}/>Create a character</button>
      </div>
      </>}
      <p className="realm-login-website"><a href="/hollowdeep-site/account.php">Website account sign in / signup</a> (separate from the game).</p>
    </div>
  </div>;
}
