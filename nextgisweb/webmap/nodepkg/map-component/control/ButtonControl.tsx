import classNames from "classnames";
import type { CSSProperties, MouseEvent, ReactNode, Ref } from "react";

import type { CreateControlOptions } from "@nextgisweb/webmap/control-container/ControlContainer";

import { MapControl } from "./MapControl";
import type { ControlProps } from "./MapControl";

import "./ButtonControl.less";

interface ButtonControlOptions extends CreateControlOptions {
  disabled?: boolean;
  children?: ReactNode;
  title?: string;
  btnStyle?: CSSProperties;
  btnClassName?: string;
  ref?: Ref<HTMLButtonElement>;
  onClick?: (event: MouseEvent<HTMLButtonElement>) => void | Promise<void>;
}

export type ButtonControlProps = ControlProps<ButtonControlOptions>;

export function ButtonControl({
  ref,
  bar = true,
  title,
  style,
  margin = true,
  btnStyle,
  children,
  disabled,
  className,
  btnClassName,
  onClick,
  ...rest
}: ButtonControlProps) {
  const onBtnClick = async (e: MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    if (onClick) await onClick(e);
  };

  return (
    <MapControl
      bar={bar}
      style={style}
      margin={margin}
      className={classNames(
        "ol-unselectable",
        "mapadapter-btn-ctrl",
        "mapadapter-ctrl-group",
        className
      )}
      {...rest}
    >
      <button
        ref={ref}
        title={title}
        disabled={disabled}
        className={btnClassName}
        aria-label={title}
        onClick={onBtnClick}
        style={btnStyle}
      >
        {children}
      </button>
    </MapControl>
  );
}
